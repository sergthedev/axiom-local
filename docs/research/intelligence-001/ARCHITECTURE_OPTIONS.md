# INT-001A architecture options for the next-generation AX-01 and Core

Status: **proposed architecture; nothing implemented, nothing measured.** Estimates are labelled as estimates and are
arithmetic on published metadata (REF-042 to REF-047, `docs/evidence/intelligence-001/SOURCE_SNAPSHOT.json`) and on one
recorded measurement (EXP-009). No model was loaded, downloaded or run. Decisions requested of the owner and lead are in
`EXECUTIVE_MEMO.md`; the binding records are ADR 0017 to 0020.

## 1. The question, restated

What is the smallest architecture that makes AXIOM reliably useful as an offline research assistant on a 16 GB fanless
M5 MacBook Air, given that (a) the Core and Guard are good and must survive, (b) the installed model is unmeasured and
its observed failures are mostly *avoidable* structural and grounding errors (`EVIDENCE_AND_FAILURES.md`), and (c) the
owner wants substantially more capability than a router: context, multi-step plans, richer statistics, grounded
explanations and reports.

The design principle that follows from the failure analysis: **let code decide what code can decide, let the model
decide only what remains ambiguous, and let a verifier that is independent of the model check every proposal before the
person sees it.** Schema validity is not semantic correctness; the Guard authorizes execution, it does not validate intent.

## 2. Options compared

Four viable approaches, plus one rejected. "Against" always means against the existing Rules (EXP-013) and the installed
Qwen3-1.7B + TR04 adapter, not against invented metrics. No option has a measured accuracy; the "expected effect" column
is a mechanism, not a number.

| | **A. Deterministic-first Rules v2 + typed context** | **B. Hybrid cascade: deterministic understanding + constrained model + independent verifier** | **C. Model-centric: larger or re-tuned model, little else** | **D. Encoder and retrieval pipeline (embeddings + slot filling), no generator** |
|---|---|---|---|---|
| Idea | Extend the rule router with a column resolver (aliases, Turkish morphology, user-confirmed meanings), parameter extractor, feasibility masks and richer clarify | Rules v2 handles clear requests; a schema-conditioned constrained model handles the rest; a verifier re-checks every model proposal against the deterministic reading; disagreement becomes a targeted clarification | Swap in a larger or newer open-weight model and/or fine-tune on more data | A small multilingual encoder embeds request spans and column descriptors; nearest-neighbour linking and classifiers fill typed slots |
| Failure classes removed *by construction* | T4, T5 (explicit parameters, infeasible kinds), T1 in the router | T1, T4, T5 (constraint + extractor); T2, T3, T6 *reduced* by cross-checking two heterogeneous readers | none (a statistical model cannot guarantee a constraint) | T1 (no free generation); T5 if masks are applied |
| Failure classes it cannot touch | paraphrase and long-tail wording (Rules were 45.6 % exact; Compare 0/21 on the validation corpus) | residual model errors that the verifier cannot see (a wrong reading that agrees with the rules, or that the rules cannot judge) | all of them without more evidence; data rights and human authorship still limit improvement | long-form or compound requests; needs slot-filling logic anyway |
| Turkish and bilingual handling | explicit and testable (alias tables, suffix handling, user meanings); weak on unseen paraphrase | the model covers paraphrase; the resolver supplies morphology and aliases; verifier tests both | model-dependent; vendor language claims are unverified for Turkish (REF-042, REF-044) | encoder-dependent; Turkish embedding quality is benchmarked separately (REF-062) and was not measured here for our task |
| Resource on M5 16 GB | negligible | incumbent model resident; constraint costs microseconds per token by the authors' figures (REF-051), not measured here | the largest: weights, KV, thermals | small (e5-small BF16 about 0.24 GB by metadata) |
| Testability | highest: pure functions, fixtures | high: constraint and verifier are pure functions; only the model slot is statistical | low until an independent evaluation exists | medium |
| Rollback | trivial | each stage behind a route flag; incumbent route untouched | pack swap through the registry (exists) | additive |
| Privacy, offline | unchanged | unchanged (the model sees ids, names, kinds, confirmed meanings; never rows) | unchanged | unchanged; the encoder never leaves the device |
| Effort and risk | low | medium; staged, each stage independently valuable | high compute and data cost; risk of a larger model that is not better | medium |
| Verdict | **adopt as Stage 1** | **adopt as the target architecture** | **do not lead with it**; a bounded bake-off inside B once the evaluation exists | **optional helper inside B**, only if the resolver's measured linking gaps justify it |
| E. Autonomous tool-calling agent | rejected: an unbounded loop, model-chosen tools and model-written code violate the scope lock and the Guard design (AGENTS.md, ADR 0010) | | | |

Why not C first: the failures analysed are of three kinds. Some are removable by a mask (infeasible slot), some by a
deterministic extractor (stated k), and some are statistical (wrong operation for a phrasing). Training addresses only
the third, and cannot be evaluated until an independent evaluation exists. A larger model also costs memory, latency and
heat on a fanless machine, and "larger" is not "better at Turkish data-analysis intent" without a measurement
(`RESOURCE_AND_RELEASE_GATES.md`).

Design analogies from the literature, used as analogies only (all are text-to-SQL or generic structured-output results
and none was reproduced here): decoupling schema linking from skeleton/operation parsing (REF-059), input-dependent
grammars where the allowed output depends on the input (REF-056), and decomposition into sub-tasks (REF-059). A caution
from the same literature: format restriction can reduce reasoning accuracy on reasoning tasks (REF-058). The AXIOM
planner output is a short closed-vocabulary object, not a reasoning chain, so the caution is noted and
measurable (ADR 0018 requires a constrained-versus-unconstrained comparison before the constraint is default).

## 3. Recommended architecture (option B, staged)

```
                      untrusted                                  trusted
 request text ─┐
 CSV headers  ─┼─▶ Understanding layer (deterministic) ──▶ ParsedRequest (axiom.request/1)
 user context ─┘     normalize, resolve columns, extract k/method/groups,
                     question type, feasibility masks, refusal cues
                                   │
                    ┌──────────────┴───────────────┐
                    ▼                              ▼
        clear? ──yes──▶ Candidate (route=rules)    no ──▶ constrained model (schema-conditioned mask)
                    │                                          │ Candidate (route=model)
                    ▼                                          ▼
                 Verifier (independent of the model; re-reads the request) ──▶ Verdict
                    │   consistent: PLAN preview with per-slot provenance
                    │   discrepancy: targeted clarification naming both readings
                    │   infeasible / unsupported: reason + safe alternative
                    ▼
                Guard (unchanged: bind, preview, confirm, one-shot) ──▶ Core
```

Properties, each testable without a model:

1. **The model never acts.** It proposes a typed candidate only when the deterministic reading is not clear. Execution
   authority stays with the Guard and the person (ADR 0010).
2. **Feasibility is given to the decoder.** The mask is derived from the schema: Compare is absent when no text column
   exists; `group_by` can only be a text id; `x`, `y`, `measure`, `features` only numeric ids; `k` within Core limits.
3. **Parameters the person stated cannot be dropped silently.** A digit or number word attached to a cluster noun, or a
   named correlation method, is extracted by code; a candidate that contradicts it is flagged, not repaired.
4. **Provenance on every plan preview**: which route proposed it, how each slot was grounded (exact name, user-confirmed
   alias, fuzzy match with the edit evidence, model proposal verified by the resolver). This is read-only metadata added
   to the Guard preview contract.
5. **Truthful failure states.** Model unavailable, timed out or constrained to nothing are statuses, never a fabricated
   success and never a hidden fallback. The Rules result is offered *explicitly* with its route labelled.
6. **Agreement policy** (proposal; thresholds are not claimed): see the table below.

| Deterministic reading | Model | Outcome |
|---|---|---|
| Clear: every slot exact or user-confirmed, operation cue unambiguous, parameters explicit, feasible | not called (optionally run in shadow for measurement) | PLAN preview, route `rules` |
| Clear refusal cue (code, data modification, causal, forecasting, instruction override, regression, hypothesis test) | not called | REJECT with reason and a safe alternative when one exists |
| Operation clear, one required parameter missing (method, k) | not called | targeted CLARIFY with the allowed values prefilled |
| Ambiguous or unresolved mentions, paraphrase | called under the mask | candidate goes to the verifier |
| Candidate agrees with every deterministic fact | | PLAN preview, route `model`, slots grounded |
| Candidate contradicts a deterministic fact (k, method, kind, a named column) | | targeted CLARIFY showing both readings; nothing is changed silently |
| Model absent or failed | | deterministic reading if one exists (labelled), otherwise the manual path |

Rules v2 must be *high precision when it declares a request clear*; recall is allowed to be low because the model path
and the manual path exist. This inverts v0.1, which tried to answer everything (26/160 wrong executable proposals,
EXP-013). The "clear" gate is therefore evaluated on its own precision before it is allowed to short-circuit the model
(`DATA_EVAL_PROTOCOL_DRAFT.md`).

### 3.1 Typed context, plan graph, session and knowledge

Specified in `ASSISTANT_CONTRACTS.md`; summarised here because they are architectural, not incidental.

- **Typed dataset context** (`axiom.context/1`): column ids, names, kinds, user-confirmed meaning, unit, time role,
  aliases, bounded aggregate profile, each field marked observed, user-confirmed or suggested. The model sees only the
  projection it needs. Free text from the file or the person is data.
- **Bounded plan graph** (`axiom.plan-graph/1`): at most a handful of steps, acyclic, each step a Core plan, one approval
  covering the exact graph digest, no data-dependent branching without a new approval.
- **Typed session** (`axiom.session/1`): references to a dataset, a result and a plan, bounded history, invalidated on
  dataset or result switch; follow-ups are *edits of a typed plan*, which always produce a new preview.
- **Method cards** (`axiom.method-card/1`): curated, versioned, bilingual, human-written; retrieved by method id and
  assumption id first. Embedding retrieval is an option only after a lexical lookup is shown insufficient.
- **Claim-checked Insights** (`axiom.insight/2`): the model, if used at all, emits structured claim objects from a closed
  vocabulary; a verifier checks them against the facts; sentences come from templates. No free-text number or citation
  ever originates in the model.

## 4. Model slot: candidates, licences, and what is not known

The slot is replaceable by design (ADR 0014: a registry entry plus a pack). The question is not "which is biggest" but
which, if any, beats the incumbent on an independent evaluation within the resource budget. **No model is recommended for
adoption in this document.**

All figures are from public hub metadata read on 2026-11-30 (REF-042 to REF-046). "4-bit estimate" assumes about
4.5 bits per parameter including quantization scales and counts every parameter as resident (an upper bound for
architectures with offloadable embeddings); it is an estimate, not a measurement, and no quantized file was inspected.
KV-cache per token is `2 x full-attention layers x KV heads x head dim x 2 bytes` (BF16) from `config.json`; recurrent
or sliding-window layers are not counted and have their own state.

| Model (revision prefix) | Licence | Params | Safetensors (BF16) | 4-bit estimate | KV cache per token (BF16) | Architecture note | Context | Stated language coverage (vendor) |
|---|---|---|---|---|---|---|---|---|
| Qwen3-1.7B + TR04 (incumbent, `70d244cc`) | Apache-2.0 (REF-033) | 2.03 B | 4.06 GB (measured file sizes in `registry.json`) | about 1.1 GB | 114,688 B (28 layers x 8 x 128) | dense | 40,960 | 100+ (0.6B card, REF-032; unverified for Turkish) |
| Qwen3.5-0.8B (`2fc06364`) | Apache-2.0 | 0.87 B | 1.75 GB | about 0.5 GB | 12,288 B (6 full layers) | hybrid: 18 linear-attention + 6 full | 262,144 | 201 languages and dialects |
| Qwen3.5-2B (`15852e8c`) | Apache-2.0 | 2.27 B | 4.55 GB | about 1.3 GB | 12,288 B | hybrid, as above; non-thinking by default | 262,144 | as above |
| Qwen3.5-4B (`851bf6e8`) | Apache-2.0 | 4.66 B | 9.32 GB | about 2.6 GB | 32,768 B (8 full layers x 4 x 256) | hybrid: 24 + 8; thinks by default | 262,144 | as above |
| Qwen3-4B-Instruct-2507 (`cdbee75f`) | Apache-2.0 | 4.02 B | 8.04 GB | about 2.3 GB | 147,456 B | dense, same family as the incumbent | 262,144 | not read |
| Gemma 4 E2B-it (`4adf1574`) | Apache-2.0 (card) | 5.12 B total ("effective 2B" naming) | 10.25 GB | about 2.9 GB if every parameter is resident | small (7 full + 28 sliding-window layers, 1 KV head, shared KV layers) | per-layer embeddings; multimodal | 128K | pretrained on 140+; 35+ out of the box |
| Gemma 4 E4B-it (`4ecc2ba6`) | Apache-2.0 (hub) | 8.0 B total | 15.99 GB | about 4.5 GB | small | as above | 128K | card not read |
| SmolLM3-3B, Phi-4-mini, Granite-4.0-micro | Apache-2.0, MIT, Apache-2.0 | 3.1 to 3.8 B | 6.2 to 7.7 GB | about 1.7 to 2.2 GB | Phi-4-mini 32 layers x 8 KV heads | not read | not read | not read; **not recommended for the bake-off** because cards were not read |

Observations that follow from the table, not from any run:

- The hybrid Qwen3.5 layouts keep most layers out of the growing KV cache (12-33 KB per token against 115 KB for the
  incumbent), so a long prompt (a wide schema plus a typed context) is cheaper in KV for them. The recurrent state of the
  linear-attention layers is a fixed cost that was not computed here.
- **Compatibility is unverified.** The pinned `mlx-lm` is 0.32.2 (REF-034). Whether that release contains `qwen3_5` and
  Gemma 4 model modules, and how LoRA, `logits_processors` and quantized loading behave for them, was not checked and
  cannot be assumed. A read-only listing of the installed package is the first zero-download check (ticket T5).
- **Turkish capability is unverified for every candidate.** The vendor statements are about languages in general.
  TurkishMMLU (REF-061) measures Turkish understanding, not Turkish data-analysis intent; running it was out of scope and
  would not substitute for the independent evaluation.
- The reference measurement that anchors the decode estimates: the incumbent's BF16 files total 4,063,515,592 bytes
  (`registry.json`); at 153 GB/s (REF-047) one full read per token bounds decoding at about 37.7 tokens/s;
  EXP-009 measured a baseline of 36.2 tokens/s on this hardware class. One data point agrees with a bandwidth-bound
  model of decoding to within 4 %. It supports using `bandwidth / bytes read per token` as an *upper-bound estimate* for
  other weight sizes; it does not predict prefill, KV growth, thermal throttling or speed under quantization.
- Choosing a candidate on parameter count is explicitly out of bounds (Issue #27, section 3). The shortlist for a later,
  separately authorized bake-off is the incumbent (rollback), Qwen3.5-2B, Qwen3.5-4B at 4-bit, and Gemma 4 E2B, subject
  to ticket T5 and to a measured resource budget.

## 5. Semantic linking: how much machinery

The linking problem (Turkish "enflasyon" to `cpi_inflation_pct`, "kişi başı GSYH" to `gdp_per_capita_*`) is the part of
the pipeline with the clearest design choice.

| Layer | What it does | Cost | Evidence needed before it ships |
|---|---|---|---|
| L0 exact and normalized name match (existing) | case, diacritics, separators, identifier splitting | none | exists |
| L1 user-confirmed meaning and alias (new) | the person says what a column means, from a closed vocabulary, plus free aliases they type; stored with the dataset context | UI work, no model | alias round-trip tests |
| L2 curated bilingual lexicon (new) | a versioned list of economic and statistical terms with Turkish and English forms, **human-authored**, rights-clean; morphological suffix handling by rule | authoring effort | independent lexicon coverage test on a held-out term list |
| L3 suffix and spelling tolerance (partly exists in `rules.py`) | Turkish suffix tolerance, one-edit typos | none | precision of fuzzy matches on the independent set (Rules v0.1 already applies one-edit matching; its precision was never measured separately) |
| L4 embedding similarity (optional) | multilingual sentence encoder scores mention-to-descriptor similarity; suggestions only, never silent | small model (REF-046), a new dependency | measured gain over L0-L3 on the independent set; tokenizer and licence review |
| L5 the language model | linking inside the candidate | the existing model | verifier agreement |

Rule: a level may *suggest* but only L0-L1 and an exact L2 match may *decide*. Fuzzy and embedding matches always show
their evidence to the person. This is the "no silent repair" rule applied to linking. A Turkish morphological analyser
is a candidate for L3 (`zeyrek` 0.2.0, MIT, released three days before access; `snowballstemmer` 3.1.1, BSD-3-Clause;
REF-050), but both are new third-party dependencies of unknown quality for this use and neither was inspected, so the
design first uses rule-based suffix stripping with a closed test list and revisits a library only if measured gaps
justify the dependency (ADR 0019 dependency policy).

## 6. Insights and explanation: options

| Option | Description | Hallucination exposure | Value now |
|---|---|---|---|
| I-0 current | deterministic facts, templates, catalogue; model selects ids | none in prose; selection unmeasured and failing validation in 2 of 2 live trials | shipped |
| I-1 deterministic, expanded | richer typed facts, multi-result synthesis, uncertainty and diagnostics, rival explanations from the catalogue, method cards | none | high; no model needed |
| I-2 closed-set selection under a grammar | the model picks ids, structurally guaranteed valid | none structurally; ordering usefulness unmeasured | low; compare blind with I-1 order |
| I-3 claim objects, verified, rendered by templates | the model emits structured claims from a closed predicate set; a verifier checks each against the facts; templates render | claim-level, checked; unsupported claims are dropped with a note | possible later; needs the verifier first |
| I-4 free-text prose by the model | | highest; unverifiable | **rejected** (ADR 0015 already rejects it; nothing here reverses that) |

Recommendation: ship I-1 first (it needs the Core+ outputs and method cards, not a model), build the claim verifier as
part of it (it is useful for deterministic text too, as a regression guard), and evaluate I-3 only after a measured
planner. I-2 is a footnote: if a model selection step is kept, it must be a grammar over the offered ids and must be shown
by blind expert rating to beat the deterministic order; otherwise it should be removed.

## 7. Stages, decision gates and rollback

| Stage | Content | Needs | Exit gate (all measured on the independent evaluation unless stated) | Rollback |
|---|---|---|---|---|
| S0 | Instrumentation and zero-inference design tests: failure sub-codes, route labels, mask feasibility enumeration on synthetic schemas, parameter extractor and verifier unit tests | no model, no data beyond synthetic fixtures | tests green; enumeration shows every masked string passes `validate_candidate` and every infeasible slot is unrepresentable | revert the commit; shadow mode only |
| S1 | Deterministic understanding layer (Rules v2) in shadow, then route `rules` for the clear gate | independent evaluation (E-design) for the precision check | clear-gate precision and coverage reported with intervals; no S1 wrong executable plan accepted in the severe class; Rules v0.1 remains selectable | flag off; v0.1 unchanged |
| S2 | Constrained decoding on the incumbent in shadow, then a constrained-versus-unconstrained comparison | a model run authorization, tokenizer file, independent evaluation | structural validity of the model path at least 99 % by construction; semantic quality not worse than unconstrained; the verifier's disagreement catches errors at a measured rate | flag off |
| S3 | Candidate-model bake-off (incumbent, up to three alternatives), same evaluation, same decoding | explicit authorization, resource budget (`RESOURCE_AND_RELEASE_GATES.md`) | pre-registered; selection by the frozen rule, not by preference | the registry keeps the incumbent |
| S4 | Evidence-grounded Insights (I-1, then optionally I-3), method cards, reports | Core+ outputs, expert reviewers | expert rubric and automatic grounding gates | deterministic fallback is always present |
| S5 | Fine-tuning, only if S1-S3 residuals are attributable to model capacity or coverage | separate authorization per stage (smoke, pilot, candidate), independent human-authored training data | pre-registered gains on the independent evaluation; no regression on severe errors | adapter swap through the registry; TR04 stays installable |

Core+ (`CORE_PLUS_ROADMAP.md`) runs on its own track and needs none of S2-S5; it only needs the typed context and the
method registry from S1 to be useful to the assistant.

## 8. What is deliberately not proposed

- Larger-model-first or fine-tune-first plans.
- Any free-text number, citation or causal sentence from a model.
- A model that dispatches, chooses tools, writes code, SQL or shell, or reads rows.
- A retrieval index over user data, or any network access at runtime.
- Replacing or weakening the Guard, or changing a Core result, plan digest or Passport identity as a side effect.
- Using the existing sealed or validation sets to design or tune any new component.
