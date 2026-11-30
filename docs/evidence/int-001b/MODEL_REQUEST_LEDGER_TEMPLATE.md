# Model request ledger: template for future authorized runs

Status: **template only. No model run is authorized by this file and none was made.** It records the columns a future,
separately authorized ledger must use so that each failed request is diagnostic. The earlier ledger
([STUDIO-005 `MODEL_REQUESTS.md`](../studio-005/MODEL_REQUESTS.md), 5 of 6 requests) is **unchanged**: it has no sub-codes
and none were back-filled.

## How to use it

1. Copy this file into the evidence folder of the authorizing issue. The issue must name the budget, the datasets (public
   or synthetic only), the build and pack under test, and who reads each Guard preview.
2. Predeclare every request (number, phase, purpose, input description) **before** the first one is sent. A reserve is
   used only if a request could not be dispatched for a non-model reason, never to ask again for a better answer.
3. Send each request through the normal application path. Fill the ledger from the application's diagnostic line and
   identifier (`axiom.diagnostic/1`, shown next to the status), not from the model's text.
4. Count every dispatched request, including failures, timeouts, cancels after dispatch and warm-ups.
5. No accuracy claim, success rate or comparison follows from a ledger of this size. Say what was observed, once.

## What may and may not be written in a row

| Allowed | Not allowed |
|---|---|
| Request number, UTC time, phase, purpose | The model's raw output, in whole or in part |
| Route actually used: `manual`, `rules` or `model` (or `none`) | The request text when it could identify a person or contains private content (describe it instead) |
| Pack id and pack version, only if the diagnostic reported them | Any absolute path, user name, machine name or file name of private data |
| Diagnostic identifier, for example `planner.semantic_invalid.wrong_column_kind` | Row values, column values, hashes of private data, tokens or digests |
| Outcome and sub-code from the closed list (below) | Free-text error messages copied from a log |
| Latency as reported by the application | Any figure not produced by the run |
| Whether a plan reached the Guard preview, and what the person decided | A claim that a request "worked" without the Guard preview having been read |

## Closed vocabulary (from `src/axiom_studio/diagnostics.py`)

- Planner outcomes: `router_unavailable`, `router_timeout`, `router_error`, `stale_response`, `invalid_json`,
  `invalid_candidate`, `semantic_invalid`, `binding_rejected`, `clarify`, `reject`, `awaiting_confirmation`, `cancelled`.
  The sub-code is the stable code of the stage that refused (for example `unknown_column_id`, `wrong_column_kind`,
  `k_out_of_range`, `worker_crashed`, `request_stale`), or the contract reason for `clarify` and `reject`.
- Insights outcomes: `ok`, `model_busy`, `model_unavailable`, `timeout`, `model_error`, `cancelled`, `validation_failed`;
  validation sub-codes `invalid_json`, `invalid_shape`, `unknown_id`, `duplicate_id`, `invalid_list`.
- `unspecified` is the safe fallback for anything outside the lists; a row with `unspecified` is a defect to report, not to
  guess about.
- If the application reports no diagnostic line (an older build), write `not recorded`; do not reconstruct one.

## Predeclared list (write before the first request)

| # | Phase | Build and pack under test | Purpose | Input (public or synthetic only) |
|---|---|---|---|---|
| 1 | | | | |

## Ledger (monotonic; one row per dispatched request)

| # | Purpose | Dispatched (UTC) | Route | Pack (id, version) | Diagnostic id | Outcome | Sub-code | Guard preview read? decision | Latency | Remaining |
|---|---|---|---|---|---|---|---|---|---|---|
| | | | | | | | | | | |

## Totals and limits (fill at the end)

- Real generation requests: _ of _ (budget). Loading a model is not a request.
- Observations (counts of outcomes only, no rates, no comparison): _
- Limits of this ledger: not independent, not a sample of a population, no accuracy claim, no evaluation data used.
