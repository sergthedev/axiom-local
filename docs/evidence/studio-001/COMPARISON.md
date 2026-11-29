# STUDIO-001-R1: before and after

All images are the same sample CSV (`examples/synthetic_regions.csv`, synthetic), the same flow and real engine
output, captured by `studio/scripts/capture-evidence.mjs` in headless Chrome through the development bridge. They are
**not** screenshots of the Tauri window.

- **Before** (rejected, commit `9d6f86c`): `screenshots/browser-dev-bridge/` (1440x900) and `screenshots/before-1280x800/`.
  The 1280x800 "before" set was captured from a clean export of that commit; the export was missing
  `studio/src/lib/format.ts` (see below), which was supplied unchanged for the capture only.
- **After** (this redesign): `screenshots/r1-after/{1440x900,1280x800,1100x760,900x700}/`, `r1-after/intro/` (frames and
  a WebM recording of a real launch) and `r1-after/logo/` (full-size lockup; flat and titanium at 16/24/32/64 px).

| Screen | Before (1280x800) | After (1280x800) |
|--------|-------------------|------------------|
| Intro (final lockup) | `before-1280x800/01-intro-1750ms.jpg` | `r1-after/intro/intro-1400ms.jpg` |
| Overview, empty | `before-1280x800/02-overview-empty.jpg` | `r1-after/1280x800/01-overview-empty.jpg` |
| Import / schema | `before-1280x800/03-schema-review.jpg` | `r1-after/1280x800/02-import-schema-review.jpg` |
| Dataset | `before-1280x800/04-dataset-explorer.jpg` | `r1-after/1280x800/03-dataset-explorer.jpg` |
| Builder + Guard confirmation | `before-1280x800/05-guard-preview-relate.jpg` | `r1-after/1280x800/04-builder-guard-confirmation.jpg` |
| Result: Relate | `before-1280x800/06-result-relate.jpg` | `r1-after/1280x800/05-result-relate.jpg` |
| Passport and replay | `before-1280x800/07-passport-and-replay.jpg` | `r1-after/1280x800/06-passport-and-replay.jpg` |
| Result: Cluster / Compare / Inspect | `before-1280x800/08..10` | `r1-after/1280x800/07..09` |
| AX-01 | `before-1280x800/11-ax01-not-connected.jpg` | `r1-after/1280x800/10-ax01-not-connected.jpg` |
| Command palette | `before-1280x800/12-command-palette.jpg` | `r1-after/1280x800/11-command-palette.jpg` |
| Real error | `before-1280x800/13-error-malformed-structured.jpg` | `r1-after/1280x800/12-error-malformed-beside-column.jpg` |
| Settings dark / light, Turkish | `before-1280x800/14-settings-turkish-light.jpg` | `r1-after/1280x800/13-16` |

## Defect found while preparing the baseline

`studio/src/lib/` (format helpers) was never committed in PR #18's first head because the repository root `.gitignore`
ignores `lib/`; a clean clone could not build the interface. Fixed by un-ignoring `studio/src/lib/` in `studio/.gitignore`
and verified by building and testing a clean `git archive` of the new head.

## Not covered

The Tauri window itself; Windows; contrast measurement tooling (contrast was reviewed by eye against the token values:
`#eceef2` on `#14171b`, secondary `#a0a8b6`, subdued `#7d8795`).
