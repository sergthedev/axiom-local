# AXIOM

**Local, offline, verifiable statistical analysis for economic data. Ask in English or Turkish; the numbers come from a deterministic engine.**

[**Download AXIOM Studio**](https://github.com/sergthedev/axiom-local/releases/tag/v0.2.0-preview.1) ·
[**Download AX-01 (model pack)**](HF_REPO_URL_PENDING) ·
[Installation guide](docs/INSTALLATION.md) ·
[Model card](MODEL_CARD.md) ·
[Technical documentation](docs/architecture.md)

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

> **Experimental research preview (`v0.2.0-preview.1`).** Not a production release, not scientifically certified, and
> not independently evaluated. Apple Silicon Macs only. The app is ad-hoc signed and **not notarized**, so macOS will ask
> you to confirm the first launch. There is no Windows or Intel Mac desktop build.

## What it is

AXIOM Studio is a desktop workbench for professors, researchers and students who want to analyse a CSV file without
writing code. You open a file, confirm how it is read, review **exactly** what will run, confirm it once, and read the
result. Everything happens on your Mac: no cloud inference, no telemetry, no accounts, no API keys.

**Why deterministic analysis matters.** A language model can write fluent but wrong numbers. In AXIOM the model never
computes anything. A separate Python engine does the mathematics, the same input always gives the same result, and every
result carries a **Passport** (dataset, plan, result and environment hashes) that can be replayed in a fresh process.

## How it works

```mermaid
flowchart TD
    A[CSV and reviewed schema] --> B[AXIOM Studio]
    B --> C[Manual or rules plan]
    B --> D[Optional AX-01 proposal]
    C --> E[AX Guard: validate and preview]
    D --> E
    E --> F[Explicit user confirmation]
    F --> G[AX Core: deterministic computation]
    G --> H[Results and Insights]
    G --> I[AX Passport and replay]
```

| Part | Role |
|---|---|
| **AX-01** | Optional small local language model (Qwen3-1.7B plus a LoRA adapter). It *proposes* a structured plan from a sentence in English or Turkish. It does not calculate. |
| **AX Guard** | Validates every plan, shows the exact preview and **requires your confirmation** before anything runs. |
| **AX Core** | Deterministic engine that performs all calculations, with explicit missing-value handling. |
| **AX Passport** | Identity hashes of data, plan, result and environment; fresh-process replay (exact match, numerical agreement, discrepancy, failure or integrity mismatch). |

Supported analyses: **Inspect** (descriptive statistics, data quality), **Relate** (Pearson, Spearman), **Compare**
(group summaries), **Cluster** (reproducible K-means), **Correlation matrix** (Pearson or Spearman, pairwise or listwise
missing values). Not supported: forecasting, regression, p-values, causal inference, arbitrary code. A correlation is not
a causal conclusion. AXIOM Studio works fully **without** AX-01 in Manual and Rules modes.

## Get started (professors and students)

1. Download `AXIOM-Studio-arm64.zip` from the [release page](https://github.com/sergthedev/axiom-local/releases/tag/v0.2.0-preview.1),
   extract it and move **AXIOM Studio** to Applications.
2. Open it (macOS will ask you to confirm: see the guide) and try **Use the synthetic example**, or open
   `demo_turkiye_ornek.csv` from the release (invented data).
3. Optional natural-language requests: download the AX-01 model pack from [Hugging Face](HF_REPO_URL_PENDING), extract it
   and use **Settings → AX-01 → Install model pack…**.

Step by step, with troubleshooting, in English and Turkish: **[Installation guide](docs/INSTALLATION.md)**.

| | AXIOM Studio | AX-01 model pack |
|---|---|---|
| Hardware | Apple Silicon Mac, macOS 13 or later | Apple Silicon Mac, **macOS 26 or later**, 16 GB recommended |
| Size | 91 MB download | 3.4 GB download |

## What has been measured, and what has not

Measured for source commit `09d440fd` (the release build): macOS and Windows Core CI and Studio CI passed
([Core run](https://github.com/sergthedev/axiom-local/actions/runs/46856078182),
[Studio run](https://github.com/sergthedev/axiom-local/actions/runs/46856078197)); the distributed ZIPs were installed
and exercised in a throwaway profile on one Mac with synthetic data, and the replays matched exactly.

**AX-01 is exploratory.** In a 10-request smoke test it proposed the correct plan for Pearson, Spearman and group
comparison in English and Turkish (6 of 6) and asked for clarification on every K-means request and on one request with
Turkish column names (4 of 4 failures). No accuracy benchmark exists for this adapter, and independent human evaluation
is not done. Training loss is not accuracy. Details: [model card](MODEL_CARD.md) and the
[distribution record](docs/evidence/final-002/README.md).

Also not established: accessibility review, other Macs or macOS versions, notarization, independent scientific
validation. Hashes establish integrity, not correctness.

## For developers

Python 3.12 and [uv](https://docs.astral.sh/uv/) are required.

```bash
uv sync --locked
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Run a reproducible synthetic example from the command line:

```bash
uv run python -m axiom analyze --data examples/synthetic_regions.csv \
  --profile examples/profiles/synthetic_regions.json --plan examples/plans/compare.json --out passport.json
uv run python -m axiom replay --passport passport.json --data examples/synthetic_regions.csv --runs 5
```

Building the desktop app from source: [Studio documentation](docs/studio/README.md) and
[Build and update](docs/studio/BUILD_AND_UPDATE.md).

| Path | Purpose |
|---|---|
| `src/axiom/` | Statistical engine, input validation, canonical results, Passport and replay |
| `src/axiom_router/` | Typed planning contracts, Guard, rule router and offline intelligence extensions |
| `src/axiom_studio/`, `studio/` | Desktop service, Insights, UI and native shell |
| `src/axbench/`, `data/axbench/`, `training/` | Research benchmark and training protocols |
| `src/axeval/`, `docs/evaluation/` | Independent evaluation preparation |
| `envs/model/` | Separate optional Apple Silicon model environment |
| `docs/` | Architecture, decisions, method cards, research and evidence |

## Contributing, citation and licence

[Contribution guide](CONTRIBUTING.md) · [Security policy](SECURITY.md) · [Citation metadata](CITATION.cff) ·
[References](REFERENCES.md) · [Development provenance](docs/evidence/AI_CONTRIBUTIONS.md)

AXIOM is licensed under the [MIT License](LICENSE). The model pack bundles Qwen3-1.7B (Apache-2.0) and other
third-party components with their own terms: see [Third-party notices](THIRD_PARTY_NOTICES.md). No release DOI has been
assigned.
