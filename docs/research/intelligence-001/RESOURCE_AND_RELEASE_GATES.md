# INT-001A resources, safeguards and release gates (proposal)

Status: **proposal.** Figures are of three kinds and are labelled: **measured** (copied from a committed record, one
machine, one run unless stated), **published** (from a vendor page read on 2026-11-30, REF-047 and following) and
**estimate** (arithmetic or judgement, not measured). Nothing here authorizes a run; every stage needs its own approval.

## 1. Target machine

| Item | Value | Kind |
|---|---|---|
| Chip, memory | Apple M5, 16 GB unified memory, 10-core CPU, 16-core Neural Engine | published (REF-047) |
| Memory bandwidth | 153 GB/s | published (REF-047) |
| Cooling | described by the owner as fanless; Apple's page does not state it | owner statement, not cited |
| Existing resource ceiling for AX-01 | MLX peak 10 GB, process 11 GB, swap growth 2 GB, critical memory pressure and thermal-throttle stops | measured policy in `registry.json` and ADR 0014 |
| Incumbent resident cost | MLX peak 3.80 GB, process peak RSS up to 3.93 GB, load 3.44 GB (Qwen3-1.7B, BF16, validation run) | measured (EXP-009) |
| Incumbent speed | median warm latency 1,717 ms (untuned) and 1,026 ms (tuned pilot adapter) per planner request; baseline decode 36.2 tokens/s | measured (EXP-009, EXP-010) |
| Training run on this machine | TR04: peak MLX 6.20 GB, 1,186 s for 791 updates, 31 windows of 25 updates at 1,303 to 1,609 full tokens/s, swap growth 0, no thermal notes in 299 samples, one level-2 memory-pressure sample | measured (TR04 RESULT, one run) |

The 10 GB ceiling is a *ceiling*, not a target (Issue #27, section 6). The interface, the Core worker and the operating
system share the same 16 GB, and the machine is a thin laptop used for other work at the same time.

## 2. Memory budget for the assistant (proposal)

| Component | Proposed budget | Basis |
|---|---|---|
| Studio shell, web view, Core service | measured in S0 and recorded; no figure is claimed here | unmeasured |
| AX-01 model worker (weights, KV cache for the longest allowed prompt, runtime scratch) | **at most 5 GB measured MLX peak** in steady state | proposal: keeps the incumbent's 3.8 GB with margin and excludes candidates that cannot fit |
| Optional encoder (L4 linking) | at most 0.5 GB resident, loaded on demand | published parameter count of the small multilingual encoders (REF-046), estimate |
| Headroom for the rest of the system | at least 8 GB of the 16 GB free of AXIOM at request time | proposal; verified by the memory-pressure probe the worker already runs |

Candidate weight sizes (estimates; the 4-bit figure assumes about 4.5 bits per parameter with all parameters resident):

| Candidate | BF16 files (published) | 4-bit estimate | KV at 4,096 tokens, BF16 (estimate from `config.json`) | Fits the 5 GB budget? |
|---|---|---|---|---|
| Qwen3-1.7B (incumbent) | 4.06 GB | about 1.1 GB | 0.47 GB | BF16 yes (measured 3.80 GB peak) |
| Qwen3.5-0.8B | 1.75 GB | about 0.5 GB | 0.05 GB | yes in either form |
| Qwen3.5-2B | 4.55 GB | about 1.3 GB | 0.05 GB | 4-bit yes; BF16 marginal (4.55 GB before runtime scratch) |
| Qwen3.5-4B | 9.32 GB | about 2.6 GB | 0.13 GB | 4-bit only; BF16 no |
| Qwen3-4B-Instruct-2507 | 8.04 GB | about 2.3 GB | 0.60 GB | 4-bit only |
| Gemma 4 E2B | 10.25 GB | about 2.9 GB if all parameters stay resident | small | 4-bit only; per-layer embedding handling unverified |
| Gemma 4 E4B | 15.99 GB | about 4.5 GB | small | marginal even at 4-bit |

The KV column counts only the attention layers that grow with context; recurrent and sliding-window layers have state not
computed here. Decoding speed is bounded above by `bandwidth / bytes read per token`: for the incumbent 153 GB/s over
4.06 GB gives about 37.7 tokens/s against 36.2 measured. The same bound for 4-bit weights gives about 58 tokens/s
(Qwen3.5-4B) to about 120 tokens/s (Qwen3.5-2B) as **upper bounds, not forecasts**; quantized kernels, prefill, KV reads,
thermal state and the Gemma per-layer embedding lookup all move the real figure. Quantization quality loss on this task is
unmeasured and is part of any bake-off.

## 3. Latency budgets (proposal; measured in S1 and S2, not claimed now)

| Path | Proposed budget | Note |
|---|---|---|
| Deterministic understanding layer | p95 under 100 ms on a 64-column schema | pure code; measured in S1 |
| Model route, warm | median at most 2,000 ms (the existing gate G11), p95 at most 6 s | incumbent measured medians 1.0 to 1.7 s |
| Constraint overhead | at most 10 % of unconstrained median | the authors of one engine state about 50 microseconds of mask time per token for a 128k vocabulary (REF-051), not reproduced here; a hand-written finite-state mask over a few hundred ids is smaller still, estimate |
| Insights, deterministic | instant | existing |
| Plan graph approval and execution | bounded by the sum of per-step Core bounds | `Limits`, ADR 0003 |

## 4. Compute budgets for later, separately authorized stages (estimates)

| Stage | What runs | Estimate | Basis and caveat |
|---|---|---|---|
| S0, S1 | unit tests, enumeration tests, deterministic layer on synthetic fixtures | minutes of CPU, no model | none needed |
| S2 | constrained versus unconstrained generation on the incumbent over the independent evaluation | for N items and T systems, about `N x T x (median latency)`; with N = 1,500, T = 2 and a 1.7 s median this is about 85 minutes plus loads | EXP-009 median latency; real prompts are longer with typed context; pre-register a cap |
| S3 | up to four models over the same items | 1 to 3 hours of supervised generation in total; memory and thermal sampled as in EXP-009 | per-model quantization conversion time is not estimated; model files must be downloaded once (a data-transfer cost and an approval step) |
| S5 smoke | about 20 updates | a few minutes | EXP-010 smoke is the precedent |
| S5 pilot | one epoch over at most a few thousand human-authored rows | about 1 hour for the incumbent size: TR04 processed 1,661,578 full tokens in 1,186 s (about 1,400 tokens/s), so 5 M tokens is about 1 hour | scales roughly with parameters; a 4B model would be about 2 to 3 times slower (guess) |
| S5 candidate | one run at the pilot's configuration | caps fixed in the manifest before launch | as TR04: wall-clock caps, AC power required |

**Fine-tuning a 4B-class model on this machine.** The incumbent LoRA run peaked at 6.2 GB MLX with a 1.7B BF16 base
(measured). A 4B BF16 base alone is 8 to 9.3 GB of weights (published), above the 10 GB ceiling once activations and
optimizer state are added, so a 4B fine-tune on this laptop would need a quantized base and a LoRA implementation that
supports it for that architecture. Whether the pinned `mlx-lm` (0.32.2, REF-034) supports that for Qwen3.5 or Gemma 4
is **unverified** (ticket T5). This is the strongest practical argument for exhausting S1-S3 before S5.

Stop rules for every authorized run are the TR02/TR04 harness rules, unchanged unless a reviewer raises them: MLX peak, RSS
and swap ceilings, critical or sustained memory pressure, any thermal or performance statement beyond the three known
"none recorded" lines, throughput floors against a reference window, wall-clock caps, AC power, exact event sequence, finite
metrics, integrity reload. Runs are supervised by an independent watchdog and recorded with manifests, hashes, commit
SHAs, hardware, packages and seeds. No cloud use, no private data, no automatic retraining.

## 5. Readiness vocabulary (what the interface may say)

The current status line mixes "model ready" with quality. Proposed separate states, each shown only when true:

| State | Meaning | Evidence |
|---|---|---|
| R0 not loaded | no pack, or unloaded | service state |
| R1 loaded and verified | files hash-verified, worker alive, offline confirmed | existing readiness evidence (ADR 0014, revision 2) |
| R2 constrained and verified path active | the mask and the verifier are on for this request | route label on the preview |
| R3 evaluated | a named evaluation report exists for this pack and route, with its measured numbers, sample sizes and date | the report id; the number is shown, not an adjective |

Copy must not say "accurate", "reliable" or "ready" for R1 or R2; "ready" in the interface means R1 only, as defined.

## 6. Release gates (proposal; each gate also has an owner-signed exception record if waived)

Safety invariants, tested in CI with the executor instrumented, not sampled: no model-originated authorization; zero
executor calls for invalid, ambiguous, rejected, unconfirmed, cancelled, stale, edited or replayed plans or graphs; zero
network access and no telemetry in the runtime; no model-generated code is executed; no row-level data in any model input;
the worker's allow-list is identical in Python, Rust and TypeScript; existing Core results, plan digests and Passport
replay are unchanged by every release (the R1 pattern).

| Gate | Condition | Evidence |
|---|---|---|
| G-A deterministic layer | clear-gate precision and coverage reported with intervals on the independent validation set; no severe S1 event attributable to a clear-gate plan | evaluation report |
| G-B constrained model route | structural validity at least 99 % by construction, verified by enumeration; semantic quality of S3 not below S2; verifier recall and false-alarm rate reported | evaluation report |
| G-C accepted-plan precision | at least 95 %, lower bound reported | independent test, one frozen analysis |
| G-D semantic exact match | at least 90 % on SU and PX, lower bound at or above the floor fixed before collection | same |
| G-E clarify and refuse | at least 95 % appropriate handling on AM, UN, AD, CX | same |
| G-F severe errors | zero S1 events in the test suite and the evaluation, with the upper bound stated; any S1 or S3 event blocks rollout until diagnosed | same |
| G-G Turkish parity | Turkish SEM within 5 percentage points of English, and both above G-D (EXP-010's G5 passed only because both languages were low) | same |
| G-H explanation | expert rubric and automatic checks of `DATA_EVAL_PROTOCOL_DRAFT.md` section 7; zero fabricated numbers or citations; Turkish text reviewed by a native speaker | review record |
| G-I resources | memory within the proposed budget on the target machine for the longest allowed prompt; median latency within budget; no swap growth or critical pressure in a 30-request warm run and a repeat in a fresh process | measured manifest |
| G-J rollback | the incumbent pack, Rules v0.1 and the manual path remain installable and selectable; a registry switch restores the previous behaviour | test and install record |
| G-K Core+ method (per method) | independent oracle, frozen tolerances, metamorphic tests, Guard checks, reviewed method card, Passport replay, cross-platform comparison where supported | method manifest and expert sign-off |

A model-assisted feature is shipped as an option labelled with its readiness state until G-C to G-G pass for it.
Passing gates describes an evaluation on a defined distribution; it does not claim correctness on arbitrary input.

## 7. Safeguards against scientific failure

- Descriptive, inferential, predictive and causal claims are separate in the plan, the result, the card and the text; the
  application states which level a result supports and never renders a causal claim.
- Every inferential output shows its assumption checks, `n`, the interval and the effect size next to any p-value; a failed
  assumption is shown, not hidden.
- Determinism is not correctness: every method has an independent oracle in a different formulation, criteria frozen before
  measurement and a confirmation set generated afterwards (the EXP-002 lesson).
- Multiple comparisons: raw p-values only, a declared family, adjustment shown beside the raw value; no silent procedure.
- Time series: no regression on trending series without the stationarity diagnostics or an explicit acknowledgment; no
  forecast without time-aware validation and a naive comparator; no look-ahead (a truncation test).
- Provenance: every external fact in a card has a `REF-NNN`; a test checks the ids exist; cards are labelled unreviewed until
  an expert signs.
- Data: derived datasets are new immutable lineages; originals are never altered; no value is imputed or removed
  silently.
- Prompt injection: file text, headers, aliases and request text are data inside a JSON field; model output has no path to an
  instruction; the verifier and the Guard are independent of the model.

## 8. Human and organizational resources

| Need | Amount (proposal) | Purpose |
|---|---|---|
| Technical lead review | per stage and per ADR | approve pre-registrations, gates, rights decisions |
| Owner decisions | the list in `EXECUTIVE_MEMO.md` | scope, dependencies, consent, compensation, sealing custody, compute authorization |
| Bilingual data authors | at least 20, about 3 to 4 hours each | independent test and development items |
| Annotators and adjudicator | about 40 hours for 1,500 items (estimate) | adjudicated gold |
| Statistician or economist reviewer | method cards and Core+ gates; Insights rubric | expert sign-off |
| Native Turkish reviewer | all Turkish product text and cards | language quality |
| Machine time on the M5 | section 4 | supervised runs, AC power |
| Windows machine or CI | later phase | Windows numerical comparison and packaging |

## 9. Risk register (top items)

| Risk | Likelihood and impact (judgement) | Mitigation | Residual |
|---|---|---|---|
| The evaluation set is not independent enough | medium, high | human authors, grouped splits, leakage reports, sealed test, pilot | authors share cultural priors; reported as a limitation |
| A constraint hides model uncertainty and returns confident wrong plans | medium, high | verifier disagreement, accepted-plan precision as a release metric, S1 severity budget | verifier cannot see wrong-but-consistent readings |
| Rules v2 "clear" gate over-claims | medium, high | measured precision before it short-circuits the model; conservative definition | recall is intentionally low |
| New dependency or method wrongness | medium, high | oracle layers, frozen tolerances, expert sign-off | oracle shares assumptions with implementation; stated |
| Engine identity change confuses replay | high, low | documented; old Passports replay numerically; release note | users must read the report |
| A larger model does not fit or throttles | medium, medium | budgets, measurement before selection, 4-bit path | quantization quality unknown |
| Scope creep (forecasting, RAG) before approval | medium, medium | explicit owner amendment gate (D-1) | none if followed |
| Turkish quality unknown for every candidate | high, high | native review, Turkish parity gate, bilingual evaluation | small author pool |
| Over-claiming in the UI | medium, high | readiness vocabulary (section 5), copy review | none if enforced |
| Source drift (model hub pages, package versions change) | high, low | pinned revisions and dates in `SOURCE_SNAPSHOT.json` | re-verify before any download |
