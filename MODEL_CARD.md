# Model card — AX-01 (no validated model exists)

**Status: no model has been trained or evaluated on this record** (an exploratory adapter exists on a separate frozen branch; see the Studio integration section at the end). Two candidate base checkpoints are identified and pinned, an
optional environment is prepared, and experiment protocols are proposed (ADR 0012). Every result field stays empty
until backed by an experiment in `docs/evidence/`.

| Field | Value |
|-------|-------|
| Intended role | Propose one `axiom.candidate/1` object (PLAN, CLARIFY or REJECT) for a Turkish, English or mixed request and a schema projection; never computes numbers, never executes; every PLAN needs explicit user confirmation through the AXIOM Guard (ADRs 0009, 0010) |
| Candidate base models | Qwen/Qwen3-0.6B at `c1899de289a04d12100db370d81485cdf75e47ca`; Qwen/Qwen3-1.7B at `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`; both Apache-2.0 (REF-032, REF-033). Not downloaded in the repository; weights are never committed |
| Selection | Not made. Rule frozen in the EXP-009 protocol before any prediction |
| Training data | AXBENCH `train` split only (synthetic, AI-generated from templates, unreviewed; [dataset card](data/axbench/DATASET_CARD.md)) — not yet used |
| Training procedure | LoRA pilot proposed (EXP-010 protocol); not run |
| Evaluation data | AXBENCH validation for development; owner-sealed final test for one frozen evaluation (ADR 0011) |
| Measured results | None for any model. The rule baseline (not a model) scored 72 of 160 on validation (EXP-008) |
| Inference configuration (planned) | Chat template from the pinned tokenizer with `enable_thinking=False`; greedy decoding; bounded output; no repair of output; offline local files only |
| Limitations and failure modes | Unknown until measured. Known risks: wrong but valid plans (hence confirmation), Turkish morphology, synthetic training data written by the same tool as the benchmark |
| Out-of-scope use | Calculation, forecasting, causal claims, code or SQL generation, data modification, general chat |

## Studio integration (STUDIO-002, 2026-11-29)

AXIOM Studio can load an *exploratory* LoRA adapter (EXP-TR04, trained on a separate frozen branch; SHA-256 `233de39937a249874791bb3936ce3317df9525f9e3d5e0317f86b9f4e0ec15ec`) on the pinned Qwen3-1.7B base as an optional local pack. Its task accuracy has **not** been measured, it is not human-validated and not deployment-ready. A bounded live session of eight synthetic requests is recorded as case observations in [docs/evidence/studio-002](docs/evidence/studio-002/README.md); it is not an evaluation. The model only proposes; the Guard and the person decide, and the Core computes.
