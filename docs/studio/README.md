# AXIOM Studio

> This page describes the existing desktop foundation and earlier native build evidence. The integrated Q4 candidate adds a manual Pearson/Spearman correlation matrix and updated deterministic Insights templates. The newer intent/claim verifiers and constrained adapter are offline or mock-only, not live routing. See the [composition manifest](../evidence/final-001/COMPOSITION_MANIFEST.md) and [remaining gaps](../evidence/final-001/Q4_GAP_STATUS.md). The latest candidate has not been packaged or exercised on a native target Mac.

A desktop interface for the deterministic Core and the Guard: open a CSV, review the schema, build a plan, review
the exact Guard preview, confirm once, see the engine's result, create a passport. STUDIO-002 adds a standalone macOS
app (local, ad-hoc signed, not notarized) and an optional local AX-01 worker. No Windows runtime exists. Rationale:
[ADR 0013](../decisions/0013-studio-architecture.md), [ADR 0014](../decisions/0014-studio-packaging-ax01-integration-and-update-contract.md).
Build, install and update: [BUILD_AND_UPDATE.md](BUILD_AND_UPDATE.md).

## Run it from source (development; the packaged app needs none of this)

Prerequisites: Python 3.12 + [uv](https://docs.astral.sh/uv/), Node 22+, Rust (`brew install rustup && rustup default stable`).

```bash
uv sync --locked              # Python environment used by the sidecar
cd studio && npm ci           # locked frontend dependencies
npm run tauri -- dev          # builds the Rust shell and opens the window
```

Browser-only iteration against the same engine (development bridge, not the desktop app): `npm run dev`, then open
`http://127.0.0.1:1420/` (add `?nointro` to skip the intro). "Open the synthetic example" loads
`examples/synthetic_regions.csv`, which is fully synthetic.

## Checks

```bash
uv run pytest && uv run ruff check . && uv run ruff format --check .   # Core + Studio service
cd studio && npm run lint && npm run typecheck && npm test && npm run build
cd studio/src-tauri && cargo test --locked
cd studio && npm run evidence                                        # regenerate documentation screenshots
```

## What works

| Area | Status |
|------|--------|
| Signature intro (pre-rendered 60 fps video of the approved Obsidian V2 reference, 3.4 s, skippable, reduced motion, still fallback) | implemented; decoder counters measured natively, not visually approved |
| Shell: tabs, collapsible and resizable navigation and inspector, command palette, status bar, EN/TR, dark/light | implemented |
| Import: native dialog, drop, explicit schema review, no guessing, structured Core errors | implemented |
| Dataset explorer: identity hashes, schema, missing counts, paginated preview | implemented |
| Manual Inspect, Relate (Pearson/Spearman), Compare, Cluster through Guard preview and one-shot confirmation | implemented |
| Manual Pearson/Spearman correlation matrix, explicit missing-data policy | implemented in the integrated candidate; native QA and expert review pending |
| Rules mode through the same Guard | implemented (rule baseline, see ADR) |
| Results with plots, limitations, JSON export (file hash equals result identity) | implemented |
| Passport creation, fresh-process replay, saved passports | implemented |
| AX-01 (optional local model: install pack, explicit load/unload, request through the Guard preview) | implemented; one bounded live session recorded; accuracy unmeasured |
| Standalone macOS app (arm64, ad-hoc signed) | implemented, launched from a moved copy; not notarized |
| Windows, notarization, accessibility audit, large-file performance work | not done |

## Design

The mark geometry is locked to the recovered original; styling is proposed and under owner review: [DESIGN_LOCK.md](DESIGN_LOCK.md). Regenerate brand assets with `uv run python studio/scripts/make-brand-assets.py`.

## Evidence

[docs/evidence/studio-002/](../evidence/studio-002/README.md) (native intro measurement, packaging checks, AX-01 live smoke), [docs/evidence/studio-001/](../evidence/studio-001/README.md) and the [before/after comparison](../evidence/studio-001/COMPARISON.md). The screenshots there were captured from the real
interface and the real engine through the **development bridge in headless Chrome**, not from the Tauri window.
