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
   no code of the verifier's `READING_BLOCKERS` in the reading (added in the review revision, section 10),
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
`consistent` (a test records this). *Superseded by the review revision (section 10): a blocked reading now admits no
plan.* Clarifications are not filtered by the reading: a `missing_cluster_count`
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
4. *(First head only; resolved in the review revision, section 10.)* Blocked readings admitted plans that satisfied
   rule 3. Now every plan is removed when the reading carries a `READING_BLOCKERS` code; the cost is that a request the
   conservative global negation rule blocks (for example "summarize gdp without missing values") can only be clarified or
   rejected through this grammar.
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

## 10. Review revision (Technical Lead, PR #39 comment 7302591700)

### 10.1 Decisions recorded (Technical Lead; for this offline version, not runtime or release clearance)

| Question (section 9) | Decision | Recorded as |
|---|---|---|
| Timing (limitation 7) | **Deferred, not passed.** Issue #33 and the clearance take precedence over the older ticket acceptance (d). State, step and trie-edge counts suffice for this offline stage; they say nothing about latency, memory suitability or model quality | section 10.4 |
| 1. Blocked readings | **Remove every PLAN** when the reading carries any code of the reviewed verifier's `READING_BLOCKERS`; refusal keeps priority; closed exclusion code; no blanket removal because `clear` is false | implemented (10.3) |
| 2. Fact-contradicting clarifications | **Deferred.** All structurally valid CLARIFY and REJECT paths stay, including fact-contradicting reasons; the independent verdict flags them. Reachability is not approval; a future live gate must not present an objectively contradicted clarification as validated or execute an insufficient-evidence plan | unchanged behaviour |
| 3. Canonical subset | **Accepted** for this offline version: the explicit exclusions (whitespace, key order, explicit nulls, escapes) stand; no general parser-equivalence or real-tokenizer coverage claim | unchanged behaviour |
| 4. ADR | a dated acceptance note on ADR 0018 on this draft, original text and gates kept | `docs/decisions/0018-...md` |

### 10.2 Tests first, actual reproductions on `6dd324f`

`tests/test_router_t3_revision.py` (22 tests) was written before the fix. On the unrevised head **21 of the 22 failed**.
Observed in this container on `6dd324f` (not reviewer runs): of the 10 blocked fixtures, **8 still admitted a PLAN**:

| Blocker (all reached by real T2 readings) | Request (invented fixture) | PLAN operations admitted on `6dd324f` |
|---|---|---|
| `format_characters` | "summarize alpha" + U+200B; "summarize " + U+202E + "alpha" | inspect; inspect |
| `negation` | "summarize alpha without beta" | inspect, relate, cluster |
| `negation` | "do not cluster alpha into 3 clusters" | cluster (with k = 3) |
| `negation` | "correlation of alpha and beta, not pearson" | none (method negated, other operations not cued) |
| `cue_inside_column_name` | "summarize k=9 and beta" on a schema with a column named `k=9` | inspect |
| `too_many_mentions` | 64 exact names plus 10 suffixed names on a 64-column schema (exactly 64 mentions kept) | inspect |
| `unexpected_parameter` | "summarize alpha, k=3"; "summarize alpha k=2" | inspect; inspect |
| `candidate_invalid` | "summarize all columns" on a schema with a name collision (the all-columns Inspect candidate names collided columns, which the validator rejects) | none (already `no_feasible_slots`) |

`candidate_invalid` turned out to be reachable naturally, so no synthetic reading fixture was needed. The one test that
passed on `6dd324f` is a control (recorded STUDIO-005 shapes stay unblocked).

### 10.3 What changed

- `constrain.py`: imports `READING_BLOCKERS` from the reviewed `verdict.py` (the same object; a test checks identity,
  so the list cannot diverge). When any of its codes is in `reading.missing`, every plan operation is excluded with the
  new closed code `reading_blocked`. Exclusion precedence is now `refusal_cue`, `reading_blocked`, `infeasible`,
  `operation_cue`, `k_unclear`, `method_unclear`, `no_feasible_slots` (`reading_blocked` is new and second; two existing
  assertions changed accordingly: a negated method and the collided all-columns case now report `reading_blocked`).
  `facts` gains `reading_blockers` (closed codes only, never request text).
- The independent oracle (`tests/_constrain_helpers.py`) states the same policy; the exhaustive fixtures are unchanged
  and their expected languages follow from the oracle (now 39,890 accepted strings over the 45 fixtures, 12 fewer than at
  `6dd324f`, all of them plans of blocked readings).
- Not changed: `axiom.request/1`, `axiom.verdict/1`, `READING_BLOCKERS` itself, the 11 checks and five outcomes, the
  candidate contract, CLARIFY and REJECT reachability, end-of-sequence behaviour, the runtime. No dependency, no wiring.
- Controls kept and tested: an unresolved suggestion ("summarize alphas"), missing columns ("summarize"), an absent
  method or `k`, clear requests, no operation cue, the recorded STUDIO-005 shapes and the 64-column bounds still admit
  plans under rule 3 exactly as before.

### 10.4 Resource note (decision on timing)

The token-mask interface is a mock API. Its input caps (262,144 tokens of up to 256 bytes) allow a very large theoretical
trie; nothing here shows it is resource-safe for a production vocabulary. An aggregate budget and a validated state and
vocabulary boundary must be reviewed before any runtime wiring. Real-tokenizer compatibility, latency and peak-memory
evaluation need separately approved work; none was attempted.

### 10.5 Results after the revision (local, Linux container)

| Check | Result |
|---|---|
| `tests/test_router_t3_revision.py` before the fix (on `6dd324f`) | 21 failed, 1 passed |
| the four T3 test files after the fix | 190 passed |
| `uv run pytest` | **1647 passed, 4 skipped** (+22 over `6dd324f`; the 4 skipped are the macOS installer tests) |
| `benchmarks/checkout_line_endings.py` | ran, exit 0 |
| `uv run ruff check .`, `uv run ruff format --check .` | clean |

The measured results of sections 4 and 6 are those of the first head `6dd324f` and are not rewritten.

