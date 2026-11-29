# STUDIO-001 evidence

**Update (R1 redesign):** the first-pass evidence below is the rejected "before". New evidence and a before/after table: [COMPARISON.md](COMPARISON.md); intro frames, recording and logo sheets are under `screenshots/r1-after/`.

## First-pass screenshots, rejected (`screenshots/browser-dev-bridge/`)

Captured by `studio/scripts/capture-evidence.mjs` (headless Chrome 158, 1440x900 at 2x, JPEG) from the production
interface served by `vite dev`, whose development bridge starts the same Python service as the desktop shell. All
clicks, including "Run analysis", are real input events; every number was computed by the engine during the capture.
The dataset is the synthetic `examples/synthetic_regions.csv`. These are **not** screenshots of the Tauri window and
were taken on one machine (MacBook Air, macOS 27) on 2026-11-29.

| File | Shows |
|------|-------|
| 01-intro-0500ms / 1150ms / 1750ms | the real intro held at three instants of its timeline (`?introAt=`), not a recording |
| 02-overview-empty | overview with no history |
| 03-schema-review | explicit schema review |
| 04-dataset-explorer | dataset identity, schema, rows |
| 05-guard-preview-relate | the exact Guard preview before any computation |
| 06-result-relate | Pearson result and sampled scatter |
| 07-passport-and-replay | passport, checks (`not_run` kept), fresh-process replay verdict |
| 08/09/10 | cluster, compare and inspect results |
| 11-ax01-not-connected | AX-01 panel |
| 12-command-palette | command palette |
| 13-error-malformed-structured | engine refusal shown with its code |
| 14-settings-turkish-light | Turkish and light theme |
| 15-overview-with-recent | genuine recent analyses |

## Test runs (this machine, 2026-11-29, branch head at report time)

- Core and Studio service: `uv run pytest`: 767 passed (main baseline 706; +61 `tests/test_studio_*.py`). `ruff check`
  and `ruff format --check` clean; `uv lock --check` clean.
- Frontend: `npm run lint`, `npm run typecheck` clean; `npm test`: 30 passed; `npm run build` succeeds.
- Rust: `cargo test`: 13 passed, including a round trip through the real Python sidecar.
- The 1,417-test figure in the issue belongs to the frozen experimental branch and is not claimed for Studio.

## Not demonstrated

Screenshots of the Tauri desktop window (macOS screen-capture permission was not available), distributable
packaging, Windows, large-file behaviour, a full accessibility audit.
