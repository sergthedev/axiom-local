# AXIOM

**Local-first, verifiable statistical analysis.**

AXIOM is an open-source research workbench for economic and statistical data. It combines a deterministic Python engine, a desktop interface and an optional local language-model planner. The model proposes an analysis; the person reviews and confirms it; the engine performs the calculations.

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE) [![Python 3.12](https://img.shields.io/badge/Python-3.12-blue.svg)](pyproject.toml)

> **Development preview — not a production release.** This branch is a documentation-cleanup candidate derived from [PR #49](https://github.com/sergthedev/axiom-local/pull/49), checkpoint `6bfe797e`. The default branch remains the earlier baseline. The integrated application has not yet been packaged, installed or native-QA approved.

## Capabilities

| Module | What it does | Status in this candidate |
|---|---|---|
| Inspect | Descriptive statistics, column profiles, missing data | Implemented |
| Relate | Pearson and Spearman correlation | Implemented |
| Compare | Group-level descriptive summaries | Implemented |
| Cluster | Reproducible K-means | Implemented |
| Correlation matrix | Pearson/Spearman; explicit pairwise or listwise missing-value policy; heatmap and table | Implemented, manual route; native QA and expert review pending |
| AX Guard | Typed plans, validation and explicit one-shot confirmation before dispatch | Implemented |
| AX Passport | Dataset, plan, result and environment identity; fresh-process replay | Implemented |
| AX Insights | Bilingual deterministic evidence and explanations, hypotheses kept separate from findings | Implemented; new claim verifier remains offline-only |
| AX-01 | Optional local Qwen3-1.7B planner with exploratory TR04 LoRA adapter | Earlier local pack and smoke integration exist; task accuracy not established |
| Intelligence extensions | Deterministic intent reader, independent verdict checker, schema-constrained output and mock logits adapter | Implemented in shadow/mock form; not wired into live generation |
| AXIOM Studio | CSV import, schema review, manual and rules modes, charts, results, history and Passport | Desktop prototype; Apple Silicon first; latest candidate native QA pending |
| Independent evaluation | Draft protocol, grouped splits, leakage and agreement checks | Preparation only; no human collection or model scoring authorized |

No forecasting, regression, p-values, causal inference, arbitrary code execution, cloud inference or telemetry. A correlation is not a causal conclusion.

## Architecture

```mermaid
flowchart TD
    A[CSV and reviewed schema] --> B[AXIOM Studio]
    B --> C[Manual or rules plan]
    B --> D[Optional AX-01 proposal]
    C --> E[AX Guard: validate and preview]
    D --> E
    E --> F[Explicit user confirmation]
    F --> G[AX Core: deterministic computation]
    G --> H[Results and AX Insights]
    G --> I[AX Passport and replay]
```

The language model does not compute statistics. The numerical engine does not depend on a model. Manual analysis works without a model pack. Identity hashes establish integrity, not correctness. See [architecture](docs/architecture.md) and [reproducibility](docs/reproducibility.md).

## Quick start — Core

Python 3.12 and [uv](https://docs.astral.sh/uv/) are required. From a checkout of this branch:

```bash
uv sync --locked
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Run a reproducible synthetic example:

```bash
uv run python -m axiom analyze --data examples/synthetic_regions.csv \\
  --profile examples/profiles/synthetic_regions.json --plan examples/plans/compare.json --out passport.json
uv run python -m axiom replay --passport passport.json --data examples/synthetic_regions.csv --runs 5
```

See [examples](examples/README.md). Replay distinguishes exact match, numerical agreement, discrepancy, execution failure and integrity mismatch.

## Desktop preview

AXIOM Studio uses Tauri 2, React and a Python sidecar. Development and local Apple Silicon build instructions are in [Studio documentation](docs/studio/README.md) and [Build and update](docs/studio/BUILD_AND_UPDATE.md). No public installer, notarized build or Windows desktop release is available. The optional model pack is separate from the application; see [model card](MODEL_CARD.md).

## Verification and current limitations

The integrated Q4 checkpoint `6bfe797e76e388434555264866cf009d8e697a06` reported **2,355 passing Python tests and 4 skipped** locally on Linux; its [Core CI](https://github.com/sergthedev/axiom-local/actions/runs/46837989921) passed on macOS and Windows, and [Studio CI](https://github.com/sergthedev/axiom-local/actions/runs/46837990018) passed on macOS. These are results for that checkpoint, not a claim of new measurements on this documentation branch.

- [Numerical validation](docs/evidence/experiments/EXP-001-issue2-numerical-validation/MANIFEST.md) and [correlation-matrix validation](docs/evidence/experiments/EXP-014-corr-matrix-validation/MANIFEST.md).
- [Composition manifest](docs/evidence/final-001/COMPOSITION_MANIFEST.md) and [remaining integration gaps](docs/evidence/final-001/Q4_GAP_STATUS.md).
- [Claims and evidence](docs/evidence/CLAIMS.md), [roadmap](docs/roadmap.md) and [independent evaluation preparation](docs/evaluation/README.md).

CI does not establish native GUI usability, model accuracy, independent scientific validation or production readiness. Native QA, staged packaging, real tokenizer/runtime compatibility and independent human evaluation remain open. Historical experiment records refer to their own pinned revisions.

## Repository structure

| Path | Purpose |
|---|---|
| `src/axiom/` | Statistical engine, input validation, canonical results, Passport and replay |
| `src/axiom_router/` | Typed planning contracts, Guard, rule router and offline intelligence extensions |
| `src/axiom_studio/`, `studio/` | Desktop service, Insights, UI and native shell |
| `src/axbench/`, `data/axbench/`, `training/` | Research benchmark and training protocols |
| `src/axeval/`, `docs/evaluation/` | Independent evaluation preparation |
| `envs/model/` | Separate optional Apple Silicon model environment |
| `tests/`, `benchmarks/`, `examples/` | Verification suites, experiment scripts and synthetic examples |
| `docs/` | Architecture, decisions, method cards, research and evidence |

## Contributing, citation and license

[Contribution guide](CONTRIBUTING.md) · [Security policy](SECURITY.md) · [Citation metadata](CITATION.cff) · [References](REFERENCES.md) · [Development provenance](docs/evidence/AI_CONTRIBUTIONS.md)

AXIOM is licensed under the [MIT License](LICENSE). Third-party models, datasets and dependencies have separate terms; see [Third-party notices](THIRD_PARTY_NOTICES.md). No release DOI has been assigned.
