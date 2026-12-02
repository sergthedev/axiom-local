# FINAL-001 Q4: gap and prerequisite status (integration candidate)

Scope: Issue #47, Q4. Everything here is **mock-only and offline**. No model, tokenizer, adapter weights,
download, timing or real data was used. Nothing is wired into a runtime path.

## 1. T0 x T4 x T1 (composed state)

| Item | Test | Status |
|---|---|---|
| Stale, superseded, expired and consumed previews get no counts; one-shot consent | `tests/test_studio_preview_lifetime.py` (executor spy wraps the service's real executor), `tests/test_guard.py` | covered, passes on the composed tree |
| Cancellation of a confirmed run, including a correlation matrix cancelled at the final checkpoints | `tests/test_composed_integration.py` (`from_end` 1 and 2), T4 cancellation tests | covered; a cancelled run leaves no result, no stored analysis and no live preview |

## 2. T2 shadow reader and verdict

Independent of any model, fail closed, no default method or `k`, no automatic execution: pinned by the accepted
T2 tests (`tests/test_router_verdict.py`, `tests/test_router_understand*.py`). The composed router file hashes
are pinned next to the T1 baselines. No new T2 behaviour was added in Q4.

## 3. T3 constraint and the mock-only logits adapter

`src/axiom_router/constrain_adapter.py` (new) adapts a T3 `TokenMask` to a per-request, logits-row processor
**over plain Python floats**. It imports no model runtime and is imported by nothing in `src` (AST-pinned in
`tests/test_router_constrain_properties.py`; the earlier "nothing imports the constraint" pin now names this
module as the single allowed importer).

| T5 gap | Mock-only handling in the adapter | Status |
|---|---|---|
| G1 id tuple to masked logits row | float row of fixed width, masked entries set to `-inf` | **closed for the mock**; dtype, array construction cost and the real `mx.array` form **unverified** |
| G2 prompt length, one advance per generated token, per-request instance, observed token validated | history must extend the previous one by exactly one token after `prompt_length`; a token the mask did not allow is refused; refusals do not mutate state | **closed for the mock** |
| G3 lazy token feedback / evaluation cost | not modelled | **open, unmeasured** |
| G4 stop-id set | up to 8 stop ids, allowed together at an accepting state, masked together elsewhere | **closed for the mock** |
| G5 one-byte coverage of every alphabet character in a real vocabulary | not testable without reading a tokenizer | **open, unverified** |
| G6 aggregate budget, logit width, vocabulary boundary | `MAX_LOGIT_WIDTH = 262144`, `MAX_VOCAB_BYTES = 8 MiB`, closed `vocabulary_too_large` / `logits_shape` errors; the vocabulary-to-index mapping of a real tokenizer is still unverified | **mock budget defined**; real mapping **open** |
| G7 per-step cost | not measured (timing prohibited) | **open, unmeasured** |

Fail-closed behaviour (T5 prerequisite P3, M32): all-masked rows, non-finite logits, wrong width, history
mismatch and a disallowed token raise a closed `AdapterError` code; no all-masked row is ever returned.

## 4. T5 prerequisites (tracked, none authorized)

| Id | Prerequisite | Status |
|---|---|---|
| P1 | Owner authorization, offline load discipline | **open** (needs owner decision) |
| P2 | Reading tokenizer files as text | **open** (needs owner approval) |
| P3 | Adapter interface decisions | **partly done, mock only**: this document, section 3 |
| P4 | Aggregate resource budget, then measurement | mock budget set; **measurement open** (separate timing authorization) |
| P5 | LoRA target policy per family | **open** |
| P6 | Quantized artifact provenance | **open** |
| P7 | Environment scope audit | **open** |
| P8 | Unchanged gates (T1 CI debt etc.) | T1 CI debt resolved earlier; remaining deferrals stay open |

## 5. T7 producer fixes and matrix route

Template `axiom.insight.templates/3`: tied extrema with true scope, relate small-n caution (a provisional
descriptive policy, not a statistical rule), exact 0.8 inclusive wording; old (`/1`, `/2`) and new goldens are
retained (`tests/test_insights_verify.py`, `tests/test_insights_q4.py`). Details in
`docs/evidence/int-001b/T7_CLAIM_VERIFIER.md` section 10.
Matrix route items (explicit method/policy, null reasons, PSD limitations, Passport/replay) are covered by the
accepted T4 tests, which pass on the composed tree. The accessible heatmap and table are frontend items: **not
exercised locally**; the exact-head Studio CI and Q5 record what was checked.

## 6. Not done, by restriction

Real runtime wiring, any model or tokenizer access, timing, native-speaker and statistician review.
