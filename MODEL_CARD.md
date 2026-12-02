# Model card: AX-01 (exploratory, research preview)

**AX-01 is an unvalidated, exploratory intent-planning model. Its task accuracy has not been measured, it is not
human-validated and it is not deployment-ready.** It is Qwen3-1.7B plus one small LoRA adapter (EXP-TR04), not a
foundation model trained from scratch. The public distribution page and its card are on Hugging Face (link on the
release page); this file is the repository record.

| Field | Value |
|-------|-------|
| Intended role | Propose one `axiom.candidate/1` object (PLAN, CLARIFY or REJECT) for a Turkish, English or mixed request and a schema projection. It never computes numbers and never executes; every PLAN needs explicit user confirmation through the AXIOM Guard (ADRs 0009, 0010) |
| Base model | `Qwen/Qwen3-1.7B` at `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`, Apache-2.0, unmodified (REF-033) |
| Adapter | LoRA rank 8, scale 20, 8 layers, `q_proj` and `v_proj`, 458,752 parameters; SHA-256 `233de39937a249874791bb3936ce3317df9525f9e3d5e0317f86b9f4e0ec15ec`; project (MIT) licence |
| Training | One exploratory epoch, 3,164 rows, 791 optimizer steps, one run on one machine ([EXP-TR04](docs/evidence/CLAIMS.md), frozen separately) |
| Training data | Synthetic project-authored request templates over table layouts from İzmir Büyükşehir Belediyesi open data (CC BY 4.0 unless stated); automated rights and label screen, no human review |
| Diagnostic loss | Validation loss 2.191 before and 0.0996 after on 376 same-generator rows. This shows the optimizer fit the template family; it is not accuracy |
| Measured task results | None. A 10-request distribution smoke test is recorded in [docs/evidence/final-002](docs/evidence/final-002/README.md): 6 correct plans (Pearson, Spearman, Compare in English and Turkish); all 3 K-means requests and 1 request with Turkish column names returned a clarification instead of a plan. It is not an evaluation |
| Inference configuration | Chat template of the pinned tokenizer with thinking disabled; greedy decoding; at most 256 new tokens; no output repair; offline local files only |
| Distribution | Optional model pack (3.4 GB ZIP, Apple Silicon, macOS 26 or later) installed from AXIOM Studio; weights are never committed to Git |
| Limitations and failure modes | Wrong but valid plans (hence confirmation), clarification instead of a plan (observed for K-means and Turkish column names), Turkish morphology, unusual column names; synthetic training data written by the same tooling as the benchmarks |
| Out-of-scope use | Calculation, forecasting, causal claims, code or SQL generation, data modification, general chat |
| Not done | Independent human evaluation, independent native-language review, held-out benchmark run for this adapter |

Earlier base-model selection (EXP-009) and a different LoRA pilot (EXP-010) are separate records; their numbers do not
describe this adapter.
