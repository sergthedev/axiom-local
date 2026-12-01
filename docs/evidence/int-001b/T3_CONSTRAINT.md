# INT-001B T3: schema-conditioned output constraint (offline automaton and mock token mask)

Issue #33 (parent #27; research #28, draft PR #29; ADR 0018). Technical Lead start clearance: Issue #33 comment
7302004528, which authorizes T3 only on the T2 head accepted in PR #38 comment 7301985631. Branch created from the exact
T2 head `e606b44be4f8a9be5e363df36ae5b63cbc5f5ac6` (remote parent checked against PR #38: open, draft, unmerged, same
head; clean tree); draft pull request targeting `claude/project-thread-097tvm` (PR #38). Nothing was merged, rebased,
cherry-picked or force-pushed; PR #36, #37 and #38 were not modified.

Status of everything below: **implemented on a draft branch and tested with invented fixtures only; not merged, not
released, not installed, not wired into any worker, route or prompt.** No model, tokenizer file, weights or pack was read
or loaded and no text was generated. The tests are unit, property and oracle regression tests of a deterministic
constraint. **They are not a model evaluation, not a benchmark (nothing is timed) and no number here is an accuracy.**

## 1. What was added

| File | What it is |
|---|---|
| `src/axiom_router/constrain.py` (new) | `build_grammar(view, reading, *, limits) -> CandidateGrammar`: the character/byte automaton over the canonical subset of `axiom.candidate/1`, conditioned on the schema projection, the limits and the T2 reading; `token_vocabulary(tokens, eos_id)`, `TokenMask(grammar, vocabulary)`: the token-mask interface over a caller-supplied vocabulary; closed error codes; version `axiom.candidate-grammar/0.1` |
| `tests/_constrain_helpers.py` (new) | the independent oracle (strict parser, canonical serializer, semantic validator, T2 verifier), a brute-force universe of canonical candidates and the exhaustive enumerator |
| `tests/test_router_constrain.py`, `tests/test_router_constrain_tokens.py`, `tests/test_router_constrain_properties.py` (new) | 168 tests (section 6) |

Unchanged (verified with `git diff e606b44 --stat` and by SHA-256 pins): `axiom.candidate/1` (`contract.py`), the
prompt, Rules v0.1, `schema.py`, `semantic.py`, the Guard policy and digest, `axiom_router/__init__.py` (the new module
is not exported), the reviewed T2 modules `understand.py` and `verdict.py` (new pins at `e606b44`), the AX-01 worker and
`registry.json`, the Core, the Studio service and UI, the intro asset, `pyproject.toml`, `uv.lock`, `envs/`,
`training/`, `data/`. No existing module imports `constrain.py` (AST test).

## 2. The canonical subset (what the automaton accepts at most)

Exactly the strings `candidate_to_json` produces: compact JSON with no whitespace, keys in the contract's model-field
order, unset CLARIFY hints omitted, no escape sequences. Key orders, vocabularies and caps are read from the contract
models at import (`KEY_ORDER`, `METHODS`, `INSPECT_MAX_COLUMNS` 256, `CLUSTER_MAX_FEATURES` 64, `CLUSTER_K_MIN` 2,
`CLUSTER_K_MAX` 999, `CLARIFY_MAX_COLUMNS` 8) and pinned by a test, so the grammar cannot drift silently from the contract.

```
PLAN     {"version":"axiom.candidate/1","action":"PLAN","operation":"inspect","columns":[ID(,ID)*]}
         ... "operation":"relate","x":ID,"y":ID,"method":("pearson"|"spearman")}
         ... "operation":"compare","group_by":ID,"measure":ID}
         ... "operation":"cluster","features":[ID(,ID)*],"k":INT}
CLARIFY  ... "action":"CLARIFY","reason":REASON[,"operation":OP][,"columns":[ID(,ID)*]]}
REJECT   ... "action":"REJECT","reason":REASON}
ID = "c" followed by the digits of a schema id, quoted; INT = canonical decimal (no sign, no leading zero)
```

**Valid candidates excluded by the canonical grammar (the parser accepts them; the grammar does not):** any JSON
whitespace (inside, before or after the object, including a trailing newline), any other key order, an explicit `null`
for an optional CLARIFY hint, and escape sequences (`c`, `\/`). Each is a test case. No claim is made that the
grammar covers every parser-accepted representation; it covers one representation of every candidate it admits.

**Bytes and UTF-8.** Every character of every accepted string is ASCII. The byte-level automaton is therefore the
character automaton on bytes below `0x80`, and every byte at or above `0x80` is dead: valid multi-byte UTF-8 (Turkish
letters), partial sequences (`C3`), malformed bytes (`FF`, `C3 28`), encoded surrogates (`ED A0 80`) and format
characters (U+200B) are never accepted. Column names never appear in a candidate, only ids, so no Turkish text needs to
be emitted.

## 3. Conditioning: what is enforced and when

The acceptance rule, checked exhaustively by the tests against an oracle that calls the existing contract code:

1. the string is canonical, `parse_candidate` accepts it and `validate_candidate` accepts it for the schema and limits
   (ids exist, kinds match, no collided column in a plan, caps hold);
2. **abstention is always available**: every `REJECT` reason and every `CLARIFY` reason, with any operation hint and
   any 1 to 8 distinct existing column ids, including collided ones (an `ambiguous_column` clarification must be able to
   name them), whatever the reading says;
3. a `PLAN` additionally needs: its operation feasible in the reading (`feasibility`), no refusal cue in the reading,
   **no check of `verify()` returning `fail`**, and, for Cluster, a `k` the reading reports as `stated` or `absent`, for
   Relate a method the reading reports as `stated` or `absent`.

What rule 3 enforces, derived from the eleven verifier checks (only facts T2 establishes objectively):

| Fact (T2 reading) | Enforced on PLAN | Not enforced |
|---|---|---|
| `k.status == "stated"` | Cluster `k` equals it (never repaired, never defaulted) | |
| `k.status` `range`, `bound`, `invalid`, `out_of_range`, `conflict`, `negated` | no Cluster plan (only abstention): the grammar never picks a value from an unclear or negated parameter | a negated `k` is never forced |
| `method.status == "stated"` | Relate method equals it | x and y order (correlation is symmetric) |
| `method.status` `conflict` or `negated` | no Relate plan | |
| effective strong operation cues (not negated, not inside a column mention) | the operation is one of them | weak cues alone constrain nothing |
| refusal cue | no plan at all; `REJECT` and `CLARIFY` stay | |
| decided column mentions (`exact`, `alias_confirmed`, `lexicon`) | every decided column is used; when no mention is unresolved, only decided columns are used | suggestions (`suffix`, `fuzzy1`, `partial`, `alias_suggested`) never constrain or decide |
| all-columns cue, no mention | Inspect names every column (impossible, so removed, if a column is collided or the cap is lower) | other operations |
| schema and limits | kinds per slot, distinct ids, no collided id in a plan, Inspect at most `min(256, max_columns)`, features at most `min(64, max_cluster_features)`, `2 <= k <= min(999, max_k)` | the Core workload cap (needs the row count; checked at binding) |

`grammar.facts` reports, with closed identifiers and column ids only (never request text), the operations a plan may
use, each excluded operation with a closed reason (`refusal_cue`, `infeasible`, `operation_cue`, `k_unclear`,
`method_unclear`, `no_feasible_slots`), the enforced `k` and method, the required columns and the abstention sets.

What the constraint does **not** do: it does not decide intent, does not dispatch, does not change the 11-check verdict
or its five outcomes, does not treat T2 `consistent` as authorization, and does not promote a suggestion to a fact. A
reading its own reader blocked (negation, format characters, a cue inside a column name, the mention cap, an unexpected
parameter) still admits plans that satisfy rule 3; the verifier then reports `insufficient_evidence`, never
`consistent` (a test records this). Clarifications are not filtered by the reading: a `missing_cluster_count`
clarification stays reachable when `k` is stated, and the verifier reports the discrepancy (recorded request #3).

## 4. Correspondence with the parser and the validator

Construction argument, checked by the tests below rather than assumed:

- **Each branch is deterministic.** Every item is self-delimiting (a literal, a prefix-free set of quoted strings, a
  quoted id, a bracketed list, an integer followed by `}`), so a branch has at most one thread and the state is a tuple of
  at most nine threads (four plan operations, four CLARIFY shapes, REJECT).
- **No dead ends.** Every transition checks that the new prefix can still be completed: an id digit is allowed only if
  it extends an id that can still be added (distinct, allowed for the slot, and leaving room for every required column
  within the length cap); `,` only if another id can be added; `]` only if every required id is present; a `k` digit only
  if some integer in the range starts with it. A plan operation whose slots cannot be filled is not offered at all
  (`no_feasible_slots`), so `"action":"PLAN"` appears only when some plan is completable. An accepting state allows no
  further character, so end-of-sequence is exact.
- **Exhaustive equivalence (acceptance a, b).** For 45 (schema, limits, request) fixtures on schemas of 0, 1, 3 and 4
  columns (mixed kinds, all numeric, one text column, a name collision, tight limits), the full language is enumerated by
  depth-first search over allowed characters (39,902 strings in total, 54 to 2,941 per fixture), and compared for
  equality with the oracle applied to a brute-force universe of every canonical candidate over one id beyond the schema
  and `k` from 0 to `max_k + 2` (up to 16,364 candidates per schema size). Any dead end or any character after
  acceptance fails the test.
- **Independently checked prefixes.** For 12 fixtures, every live prefix and every one-character extension by the
  alphabet plus whitespace, backslash, NUL, DEL and non-ASCII characters is judged live exactly when some
  oracle-accepted string continues it.
- **Gold candidates (acceptance c).** The clear candidate and every proposal candidate (plan, clarify, reject) of 480
  seeded synthetic requests over generated schemas are accepted; on the recorded STUDIO-005 shapes the recorded Compare
  candidate on the all-numeric schema is unreachable (`infeasible`), the Relate clarification is accepted, and on the
  provinces shape the stated `k = 4` is enforced.
- **Mutation check of the tests** (run during development, not committed): disabling, one at a time, the capacity check
  of lists, the position check of slot pairs, the second-position required check, the operation-cue gate, the refusal
  gate, the unclear-`k` gate, the named-column restriction, the all-columns requirement, the list-close check or the
  `k` range check made at least one test fail (the second-position check and the `k` range check only after a fixture with
  an unresolved mention and a default-limits `k` test were added). Disabling the T2 feasibility gate made no test fail:
  feasibility is implied by the slot sets (a test checks the two agree), so the gate is defence in depth.

## 5. Token-mask interface (mock vocabularies only)

`token_vocabulary({id: bytes}, eos_id)` validates a caller-supplied vocabulary (distinct non-negative ids, 1 to 256 bytes
per token, at most 262,144 tokens, end-of-sequence id separate). `TokenMask` builds a byte trie and returns the allowed
token ids for a state: a token is allowed when every one of its bytes keeps the prefix completable; end-of-sequence is
allowed exactly when the prefix is a complete accepted candidate; after it, nothing is allowed. The vocabulary must
contain each character of the grammar's alphabet as a single-byte token (`vocabulary_incomplete` otherwise), which makes
token-level dead ends impossible: any live character prefix can be continued and finished with single-byte tokens.

Tests use only hand-written vocabularies: all printable ASCII bytes plus multi-character tokens that cross item
boundaries (`","`, `],"k":`, `"c1`, `3}`, the whole head), whitespace tokens, Turkish letters, partial and malformed
UTF-8, an encoded surrogate, U+200B and NUL. The mask equals a brute-force reference (feed each token's bytes to the
character automaton) at every step of 240 seeded constrained walks; every walk ends with a candidate the oracle accepts.
**No real tokenizer was read** (that needs the owner's separate permission; ADR 0018 item 3 and the T3 ticket text).

## 6. Tests and results

| File | Tests | What |
|---|---|---|
| `test_router_constrain.py` | 117 | exhaustive equivalence (45 fixtures), one-step prefixes (12), abstention always available, T2 feasibility consumed, enforced and non-enforced facts (stated, unclear, negated `k`; method; named columns; suggestions; all-columns cue; operation cues; refusal), infeasible slots, limits, 10 parser-accepted non-canonical forms, 27 invalid strings (early and late end, duplicate and extra keys, duplicate features, leading zeros, empty lists, wrong reasons, BOM, non-ASCII), clarification hint cap, bytes and UTF-8, input contract, pinned constants, facts without request text, immutable states |
| `test_router_constrain_tokens.py` | 18 | mask equals brute force along seeded walks (4 requests), early and late end of sequence, multi-character tokens across boundaries, whitespace / non-ASCII / partial / malformed tokens never allowed, vocabulary completeness and contract, unknown tokens and bad states, deterministic masks |
| `test_router_constrain_properties.py` | 33 | 64-column random walks (3 schema kinds x 6 requests, 12 walks each, lists past 100 characters) within state and step bounds and passing the oracle; 64 features reachable and the feature cap enforced; 300 one-character mutations at 64 columns agree with the oracle; gold candidates of seeded requests; recorded shapes; documented limits; identical language and facts across processes with `PYTHONHASHSEED` 0 and 12345; import boundary; T2 modules pinned; no existing module imports the constraint; no model runtime loaded on import |

**Bounds checked (counts, not timing):** at most 9 threads per state; per thread at most 3 id digits and one integer bit
set of at most 64 bits; one character step costs at most 64 id checks per thread (at most 576), counted by instrumenting
the id check during the 64-column walks; a mask call evaluates at most one edge per trie edge (asserted); every accepted
string at 64 columns stays under the contract's 4,096-byte cap. No combinatorial list of columns is built anywhere.

| Check (local, Linux container, Python 3.12 via uv) | Result |
|---|---|
| Baseline at the T2 head `e606b44` before any change | `uv run pytest`: 1457 passed, 4 skipped |
| `uv run pytest` after T3 | **1625 passed, 4 skipped** (+168; the 4 skipped are the macOS installer tests) |
| `benchmarks/checkout_line_endings.py` | ran, no mismatch reported |
| macOS and Windows Core and Studio CI | recorded on the pull request with the exact head |
| `uv run ruff check .`, `uv run ruff format --check .` | clean |
| Frontend (vitest, `tsc`, eslint) and `cargo test` | not run locally: no frontend or Rust file changed; the Studio workflow runs them in CI on macOS |

## 7. Limitations

1. **Structure and represented facts only, not meaning.** An accepted plan can be the wrong analysis: with no request
   facts any feasible plan and any `k` within limits is admitted; with no stated method both methods are admitted; a
   suggestion never constrains, so an unrelated column can be admitted while a mention is unresolved. A test records these
   cases and that the verifier calls them `insufficient_evidence`, not `consistent`.
2. **Coupled to the T2 reader.** The facts are only as good as the T2 word tables, which are small, implementation-authored
   and unmeasured. A fact T2 misses is not enforced; a fact T2 misreads would be enforced (for example a misread `k`). The
   validator, the verifier, the Guard and the confirmation remain the authorities.
3. **Canonical subset only** (section 2). A model that emits whitespace or another key order is blocked by the mask,
   which is the intended effect; nothing about the effect of this on generation quality is known (REF-058 warns that format
   restriction can lower accuracy; measuring it needs the independent protocol and the owner's permission).
4. **Blocked readings still admit plans** (section 3). Whether a blocked reading should remove plans entirely is a design
   question for review; this version leaves the decision to the verifier and keeps the model path usable for readings the
   global negation rule blocks.
5. **Clarifications are not filtered by facts.** A clarification the verifier would call a discrepancy stays reachable
   (abstention is never removed); the verifier reports it.
6. **Token level.** Tested only on invented vocabularies. A real tokenizer's normalization, byte fallback, special tokens
   and pre-tokenizer spaces are not exercised; the single-byte coverage requirement is checked at construction. The mask
   is not a `logits_processors` callable and is not wired into any worker (a separate ticket).
7. **No timing.** The T3 ticket text asked for mask-build time on a 64-column schema to be measured; Issue #33 and the
   clearance forbid timing benchmarks, so state, step and trie-edge counts are reported instead.
8. The T2 feasibility gate is redundant with the slot sets (section 4); it is kept as defence in depth.
9. `max_k` and the other limits must be the same as those passed to `understand`; a reading made with a larger cap can
   report a stated `k` that the grammar's cap then excludes (the plan is removed, never repaired).

## 8. What was not done (restrictions kept)

No model load, download, generation or inference; no tokenizer, weights or pack read; no training; no benchmark,
including timing; no validation, held-out or sealed file opened; no human data collection; no network in the runtime; no
installation; no new dependency (`llguidance` stays a documented future option); no worker wiring, `logits_processors`,
prompt, Guard, Core, Rules, UI, registry or legacy Passport change; no change to `axiom.candidate/1`,
`axiom.request/1`, `axiom.verdict/1` or the 11-check five-outcome contract; no merge, rebase, cherry-pick or force-push;
PR #26, #29, #36, #37, #38 and the frozen experiment branches (#11, #13, #15, #16) untouched; T4, T6 and later work not
started.

## 9. Questions for review

1. Should a reading blocked by its reader (`READING_BLOCKERS`) remove every plan from the grammar, or stay as in this
   version (plans admitted under rule 3, verdict `insufficient_evidence`)?
2. Should clarifications that contradict an established fact (`missing_cluster_count` with a stated `k`,
   `missing_correlation_method` with a stated method) be removed, or stay reachable as now?
3. Is the canonical subset (no whitespace, field order) acceptable as the only admitted representation?
4. Do the grammar's design decisions (sections 2 and 3) need an ADR addendum to ADR 0018, or is this report enough for the
   draft?
