# INT-001A proposed tickets, priorities and dependencies

Historical status (INT-001A, as written on 2026-11-30, kept as the record of the proposal): **proposal. No ticket below
was open, approved or started.** Per Issue #27 they were roadmap labels, not permissions. Each needed its own approval
before any branch or code existed. "Boundary" lists what a ticket may *not* do even once approved. The tables and ticket
text below are that proposal; the current status is the next block.

> **Current status (Issue #31 and its follow-ups; updated in INT-001B T1 revision; T2 row updated in INT-001B T2; T3 row updated in INT-001B T3).**
>
> | Ticket | Issue | Current status |
> |---|---|---|
> | T0 | draft PR #36 | independent product fix, reviewed separately; not merged, not part of this branch |
> | T1 | Issue #31, draft PR #37 | implemented as a draft, under technical review; final acceptance pending |
> | T2 | Issue #32 | start authorized on the T1 head (Issue #32 comment 7292658992); implemented as a draft stacked on PR #37, shadow only, under technical review ([T2 report](../../evidence/int-001b/T2_UNDERSTANDING.md)) |
> | T3 | Issue #33 | start authorized on the accepted T2 head `e606b44` (Issue #33 comment 7302004528, after the T2 acceptance in PR #38 comment 7301985631); implemented as a draft stacked on PR #38: offline automaton and mock token mask, not wired, under technical review ([T3 report](../../evidence/int-001b/T3_CONSTRAINT.md)) |
> | T4 | Issue #34 | open, approved in principle (the correlation matrix only), **blocked** until T0 and T1 are reviewed and the governance and scope lock are accepted (start gate) |
> | T5 | none | **not separately authorized** |
> | T6 | Issue #35 | open, approved in principle (preparation only, no collection or scoring), **blocked** until T0 and T1 are reviewed and the evaluation-governance preparation is approved (start gate) |
> | T7 | none | **not separately authorized** |
>
> "Approved in principle" is not a start: no T4 or T6 work has begun (T2 and T3 began at their gates), and each begins only at its own technical
> start gate. The dependency order below is unchanged and nothing here expands any authorization. Decisions D-1 to D-3,
> D-5, D-7 and D-8 to D-11 have a recorded outcome in
> [GOVERNANCE_STATUS.md](../../evidence/int-001b/GOVERNANCE_STATUS.md); ADRs 0017 to 0020 are accepted as bounded design
> decisions (not runtime authorizations). Lines that carry an *Amended* note were changed after the proposal.

## 1. Priority and dependency table

Priority reflects expected harm removed per unit of risk and effort (`EVIDENCE_AND_FAILURES.md`, section 6).

| ID | Title | Kind | Depends on | Approval needed from | Unblocks |
|---|---|---|---|---|---|
| T0 | R1 follow-up: keep the Studio preview pointer consistent with the Guard | small fix, Studio service | none | technical lead (choose: on PR #26 or separate) | none |
| T1 | Record planner and Insights failure sub-codes and route labels | small, additive | none | technical lead | T2 diagnostics, every later ledger |
| T2 | INT-001B-1: deterministic understanding layer v0, shadow only | implementation, no model | ADR 0017 accepted | owner + technical lead | T3, T7, assistant S1 |
| T3 | INT-001B-2: schema-conditioned output mask, enumeration tests | implementation, no model | T2 (parameter and feasibility logic), ADR 0018 | technical lead | S2 constrained route |
| T4 | CORE-PLUS-1a: correlation matrix with explicit missing-data policy | implementation, Core | ADR 0019 accepted | owner (scope) + technical lead | CP1 remainder, CP2 |
| T5 | INT-001B-3: read-only compatibility audit of the pinned model runtime | audit, no download | none | owner (read access to the installed packages) | S3 model bake-off planning |
| T6 | INT-001C-0: evaluation package: consent text, annotation guide, dataset card, leakage and agreement tools | docs and tools on synthetic fixtures | ADR 0020 accepted | owner (consent, licence, compensation, custody) | pilot authoring, every comparison |
| T7 | INT-001E-0: deterministic claim verifier for existing Insights facts | implementation, no model | T2 vocabulary (optional) | technical lead | I-1 expanded insights, any model-assisted insight |
| later | INT-001D, INT-001E, INT-001F: model bake-off, grounded assistant and reports, integration and release | | T2, T3, T5, T6 and approvals | explicit per stage | |

```
T0 ──────────────────────────────────────────────┐ (independent)
T1 ──▶ T2 ──▶ T3 ──▶ [S2 constrained shadow run: needs run authorization + T6 data]
        │                         ▲
        └──▶ T7                   │
T5 ───────────────────────────────┘ (model compatibility)
T6 ───────────────▶ pilot authoring ──▶ validation/test freeze ──▶ [S1 gate, S2, S3 comparisons]
T4 ──▶ CP1 remainder ──▶ CP2 (needs D-3) ──▶ CP3 (needs D-1, D-4)
```

Recommended order when approved: T0 and T1 (hours), T2 and T5 in parallel, then T3, with T6 starting as soon as the owner
decides D-7. T4 can run in parallel with all of them because Core+ does not depend on the model track. The next decision
for the owner and lead is **whether to approve a bounded hybrid routing and context implementation (T1 to T3) and the first
Core+ method (T4), not whether to train a larger model.**

## 2. The first tickets in detail

### T0. R1 follow-up: preview pointer consistency

- **Finding.** `Service._latest_view` is a Studio bookkeeping pointer; it is not cleared when a newer request supersedes the
  Guard's open previews and it does not check the Guard's expiry (`EVIDENCE_AND_FAILURES.md`, section 7, item 3). No
  authorization bypass follows by reading: `confirm_run` always goes through `Guard.confirm`.
- **Change.** `op_propose_rules` and `op_ax01_propose` clear `_latest_view` when they open a request (before the answer), and
  `preview_eligibility` additionally asks the Guard whether the token's record is still pending and unexpired through a
  read-only query. No Core, Guard-policy or plan change.
- **Acceptance.** Tests: (a) a preview followed by a request that returns CLARIFY or REJECT makes `preview_eligibility`
  answer `preview_not_current`; (b) a preview older than the TTL (test clock) does the same; (c) the current preview still
  answers with the exact counts of R1's regression test; (d) the allow-list, Core result, plan digest and Passport replay
  tests are unchanged; (e) a negative test confirms `confirm_run` still refuses a superseded or expired token.
- **Boundary.** Studio service only; the Guard's public behaviour does not change; no model request; do not touch the
  STUDIO-005 ledger. The ticket does not claim a vulnerability; if the check in (e) fails the finding is re-reported.

### T1. Failure sub-codes and route labels

- **Change.** The planner and Insights outcomes already carry a stable error code in the service (`error=exc.code`). Record
  it in the status object the interface shows and in the next model-request ledger template, together with the route
  (`rules`, `model`, `manual`) and the pack id. Optional bounded counters (counts of codes, not text) in memory only.
- **Acceptance.** Tests with the labelled FAKE worker for each Insights code (`invalid_json`, `invalid_shape`, `unknown_id`,
  `duplicate_id`, `invalid_list`) and each planner Guard status; the interface shows a one-line, translated reason; no text
  from the model is stored or displayed.
- **Boundary.** No real model request. No change to any prompt, hash, decoding parameter or validator. No telemetry: the
  codes stay on the device and appear only in the status and in files the person chooses to export.

### T2. INT-001B-1: deterministic understanding layer v0 (shadow)

- **Content.** New module `src/axiom_router/understand.py` (no ML import; not part of the `axiom` package, so engine
  identity is unchanged): `axiom.request/1` reading; a parameter extractor for `k` (digits, Turkish and English number
  words, `k=4`, noun-adjacent forms) and for correlation method names; feasibility masks from the schema projection;
  refusal cues reused from the existing reject reasons; the closed verifier checks of `axiom.verdict/1`. Exposed
  as a pure function and as a shadow output next to the existing Rules router; no change to the default route.
- **Acceptance (all with synthetic fixtures written for unit tests, which are not an evaluation).**
  1. Property tests: with a stated `k` in any of the supported forms the reading contains that `k`; with no stated `k`
     it contains none; the same for methods; a request without a text column never reports Compare as feasible.
  2. Every `clear = true` reading converts to a candidate that passes `validate_candidate` on its schema.
  3. For a fixture set of schemas, enumeration of every candidate the mask would allow passes `validate_candidate`.
  4. A set of regression fixtures reproducing the three STUDIO-005 request shapes (no data values) produces the readings
     described in `ASSISTANT_CONTRACTS.md` J1 and J2, with the stated reasons; these are recorded as *designed behaviour*,
     not as accuracy.
  5. The module imports no ML library; the Guard, `axiom.candidate/1`, `axiom.prompt/1`, the planner prompt hash and the
     registry are unchanged (existing pinning tests pass).
  6. `ruff`, the full Python suite and the cross-platform CI pass.
- **Boundary.** No model load, no generation, no use of any held-out, validation or sealed file, no scoring or benchmark
  claim, no UI route change (shadow output only), no new dependency, no change to Rules v0.1 (`axiom.rules/0.1` stays
  byte-for-byte), no alias or lexicon content beyond a small documented test list.

### T3. INT-001B-2: schema-conditioned output mask

- **Content.** A pure-Python finite-state description of `axiom.candidate/1` conditioned on a schema projection and a
  feasibility result, with two layers: (i) a character-level automaton that can be tested without any tokenizer; (ii) a
  token-level mask builder over a tokenizer vocabulary supplied by the caller. The runtime hook is the `logits_processors`
  argument of the pinned generation function (REF-048); wiring it into the worker is a *separate* ticket.
- **Acceptance.** (a) Exhaustive enumeration, for several synthetic schemas including an all-numeric one and one at 64
  columns, of every string the character automaton accepts; each parses with `parse_candidate` and passes
  `validate_candidate`; (b) every string with an infeasible slot (numeric id in `group_by`, text id in `x`, Compare when no
  text column exists, `k` outside Core limits) is rejected by the automaton; (c) the automaton accepts the gold candidate of
  each synthetic fixture request; (d) mask-build time on a 64-column schema is measured and reported (a CPU benchmark of the
  tool, not a model benchmark); (e) a test records the known limits of the approach (it constrains structure and
  feasibility, not meaning).
- **Boundary.** Part (ii) may read a tokenizer *file* only if the owner approves reading the installed pack; no weights
  are loaded, no text is generated, no model is run. Wiring into the worker, any live generation and the constrained versus
  unconstrained comparison are separate approvals. No new dependency; `llguidance` is a documented fallback to evaluate
  only if the hand-written mask proves inadequate (ADR 0018).

### T4. CORE-PLUS-1a: correlation matrix

- **Content.** The method of `CORE_PLUS_ROADMAP.md` section 3.1: new plan tag, result block, Passport schema entries, Guard
  checks, interface table and heatmap, insight facts, method card, ADR 0019 accepted first.
- **Acceptance.** (a) Tolerances and families frozen and committed before any measurement; (b) exact-rational oracle
  agreement per cell on seeded families, plus a **confirmation set generated after the freeze**; (c) cross-checks with
  scipy and numpy; (d) metamorphic tests of the roadmap; (e) both missing-data policies tested for `n` per cell and for
  the not-positive-semi-definite case with an explicit fixture; (f) the four existing operations' results, plan digests and
  Passport replays are identical to a direct Core run before and after (R1 pattern); (g) fresh-process replay of a new
  Passport returns `exact_match` on the development machine, and a Windows CI comparison report is recorded; (h) a
  reviewed English and Turkish method card; (i) documentation states the engine-identity change.
- **Boundary.** No inferential output; no new shipped package: `scipy` is made a **direct dependency pinned to the version already locked** in this ticket (*Amended by Issue #31: ADR 0019's direct-pin policy governs; this line previously said "remains transitive"*); `statsmodels` and high-precision oracles are development-only and only if needed; no change to
  existing result bytes; no interface copy that implies causation.

### T5 to T7 in brief

- **T5 compatibility audit.** Read the installed `mlx-lm` 0.32.2 package listing and its LoRA and quantization options on
  the development machine; list whether `qwen3_5` and Gemma 4 modules exist; verify that `logits_processors` is accepted
  by the pinned `stream_generate`; record tokenizer chat-template flags for the candidates (hub metadata only). No
  download, no weights, no import of a model. Output: a table in the evidence folder.
- **T6 evaluation package.** Consent text, annotation guide, dataset card, leakage and agreement tools tested on synthetic
  fixtures, a pre-registration template, the pilot plan of section 9 of the protocol. No collection from people before the
  owner approves; no model-generated test items.
- **T7 claim verifier.** The predicate list and verifier of `ASSISTANT_CONTRACTS.md` section 8 applied to the existing
  deterministic facts and templates, as a regression guard for Insights text in both languages. No model.

## 3. Decisions requested of the owner and the technical lead

| ID | Decision | Recommendation |
|---|---|---|
| D-1 | Amend the AGENTS.md scope lock for (a) method knowledge cards by lookup, (b) benchmark forecasting, (c) any retrieval beyond lookup | (a) yes now; (b) defer until CP2 is accepted; (c) no, until lookup is shown insufficient |
| D-2 | Move ADR 0017 and ADR 0018 (hybrid architecture, constrained generation and verification) from Proposed to Accepted | yes, as the basis of T1 to T3 |
| D-3 | Dependency policy: `scipy` direct and pinned; `statsmodels` and a high-precision library only as development oracles; no `pandas` | yes |
| D-4 | Route for stationarity tests (transcribed tables versus a dependency) | defer to CP3; no action now |
| D-5 | Engine identity policy for Core+ (accept the identity change versus a Passport 2) | accept the change for CP1; revisit with evidence |
| D-6 | Product language for inference: intervals and effect sizes first, p-values secondary, no stars; reviewer for method cards | yes; name the expert reviewer |
| D-7 | Evaluation governance: consent, licence of authored items, compensation, author count (20), sealed-test custody | needed before T6 collection |
| D-8 | Insights model selection: pause the model's id selection until blind expert comparison shows a benefit | yes (deterministic order stays; the button can stay labelled experimental) |
| D-9 | Policy for relationship questions without a named method (ask, or show both Pearson and Spearman) | ask, with one-line explanations; revisit with user evidence |
| D-10 | Compute authorization for a constrained shadow run and a later bake-off, with the shortlist in `ARCHITECTURE_OPTIONS.md` | not now; request after T2, T3, T5 and T6 |
| D-11 | Resolve the ADR numbering collision (TR branches use 0013 and 0014 differently from Studio) | technical lead to assign |

## 4. What no ticket here may do

Train or fine-tune, run a model, run a benchmark, score on the sealed, validation or held-out files, install an application or a
model pack, add a dependency not named in an accepted ADR, change the Guard's authorization semantics, change any existing
result, plan digest or Passport, publish credentials or absolute local paths, or merge anything.
