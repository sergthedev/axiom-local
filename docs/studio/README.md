# AXIOM Studio (STUDIO-001, first slice)

A desktop interface for the deterministic Core and the Guard: open a CSV, review the schema, build a plan, review
the exact Guard preview, confirm once, see the engine's result, create a passport. **Development launch only.**
No distributable build, no signing, no Windows runtime and no AX-01 model exist. Rationale: [ADR 0013](../decisions/0013-studio-architecture.md).

## Run it (macOS, Apple Silicon)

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
cd studio/src-tauri && cargo test
cd studio && npm run evidence                                        # regenerate documentation screenshots
```

## What works

| Area | Status |
|------|--------|
| Signature intro (SVG/CSS, ~2 s, skippable, reduced motion) | implemented |
| Shell: tabs, collapsible and resizable navigation and inspector, command palette, status bar, EN/TR, dark/light | implemented |
| Import: native dialog, drop, explicit schema review, no guessing, structured Core errors | implemented |
| Dataset explorer: identity hashes, schema, missing counts, paginated preview | implemented |
| Manual Inspect, Relate (Pearson/Spearman), Compare, Cluster through Guard preview and one-shot confirmation | implemented |
| Rules mode through the same Guard | implemented (rule baseline, see ADR) |
| Results with plots, limitations, JSON export (file hash equals result identity) | implemented |
| Passport creation, fresh-process replay, saved passports | implemented |
| AX-01 panel | contract only, "Not connected" |
| Packaging, Windows, accessibility audit, large-file performance work | not done |

## Design

The mark geometry is locked to the recovered original; styling is proposed and under owner review: [DESIGN_LOCK.md](DESIGN_LOCK.md). Regenerate brand assets with `uv run python studio/scripts/make-brand-assets.py`.

## Evidence

[docs/evidence/studio-001/](../evidence/studio-001/README.md) and the [before/after comparison](../evidence/studio-001/COMPARISON.md). The screenshots there were captured from the real
interface and the real engine through the **development bridge in headless Chrome**, not from the Tauri window.
