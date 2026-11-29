# ADR 0013: AXIOM Studio desktop architecture, bridge protocol and design system

- Status: Proposed (awaiting technical review and owner approval)
- Date: 2026-11-29
- Issue / PR: Issue #17 (STUDIO-001); draft PR on branch `feat/studio-001-foundation`, cut from `main` at `92f11e9`

## Context

The owner wants a usable desktop application on top of the existing deterministic Core and the Guard, with no
network at runtime, no arbitrary shell and no UI-side approval. Rust and Node toolchains were not installed; the
owner approved the build-time installs for this sprint on 2026-11-29.

## Decision

1. **Layers.** React/TypeScript presentation (`studio/src`) -> restricted Tauri 2 shell (`studio/src-tauri`) -> one
   private Python sidecar (`src/axiom_studio`) -> unchanged Core (`src/axiom`) and Guard (`src/axiom_router`).
   Nothing under `src/axiom` or `src/axiom_router` was modified (`git diff 92f11e9 -- src/axiom src/axiom_router`
   is empty).
2. **Protocol `axiom.studio/1`.** JSON lines on the sidecar's stdio; envelope `{v, id, op, params}`; strict JSON
   (no duplicate keys, no NaN); requests <= 1 MiB, responses <= 48 MiB; every request has an id and gets exactly one
   response; unknown operations, extra parameters and unknown envelope fields are refused. No socket, no port, no
   shell. The operation allow-list is identical in Python, Rust and TypeScript (a test enforces it).
3. **Authority stays in Python.** The service holds the datasets, the one session Guard, every preview, result and
   passport. The UI only submits the token and digest the service issued; the Guard checks them once, against the
   current dataset snapshot. The UI also ignores synthetic (untrusted) click events on "Run analysis".
4. **Files.** A path reaches Python only as a grant created by a native dialog or a drop, kept in a Rust table; the
   web view holds opaque ids. The source CSV is read once and never modified. The shell runs Python as
   `python -I -m axiom_studio` with a cleared environment.
5. **CSV import.** The Core still requires an explicit profile. Studio proposes one from a bounded sample
   (`csvprobe`), never decides an ambiguous delimiter or decimal mark (the choice is left empty and the load button
   stays disabled), flags thousands separators, identifier-like numbers and BOMs, and shows the proposal for explicit
   confirmation. The Core then validates the whole file and its structured error is shown unchanged.
6. **Execution and cancellation.** Heavy operations run on one worker thread so the service stays responsive. A
   running analysis cannot be interrupted; the UI says so. Cancellation is truthful only for previews.
7. **Passports.** Created by the existing fresh-process `analyze` path and compared with the in-session result
   hash; replay uses the existing `replay`. The UI shows the checks verbatim (`not_run` stays `not_run`).
8. **Display aids** (preview rows, plot points, display histograms) are derived by Studio from the loaded dataset
   and labelled as such; plots are sampled deterministically (evenly spaced rows) and labelled.
9. **Persistence.** Bounded JSON files in the app data folder with atomic writes; results and passports are
   content-addressed and never overwritten with different bytes; a recent-analysis entry exists only for an analysis
   actually executed here. Settings are validated against a fixed schema.
10. **Design system.** CSS tokens (Obsidian x Titanium x Soft Glass) with a token-based light theme; Inter Variable
    and IBM Plex Mono bundled locally (SIL OFL 1.1); Lucide icons (ISC); hand-written SVG charts instead of a chart
    library (fewer dependencies, full control of accessibility and labelling). EN and TR catalogues are typed so a
    missing translation fails the type check. The two-piece triangular mark and wordmark are **proposed**, not
    approved brand assets. The signature intro is SVG and CSS, about 2 s, plays once, is skippable, and respects
    reduced motion.
11. **AX-01.** Interface and state contract only: visibly "Not connected"; no model code, weights or generation.
12. **Development bridge.** `vite dev` includes a plugin that starts the same sidecar for browser-based iteration
    and screenshots (loopback only, grants limited to the examples folder and the temp folder). It is excluded from
    builds and from the test run and is not the desktop application.

## Alternatives considered

- Electron: larger and less native; kept as the fallback had Rust been declined.
- HTTP/WebSocket server for the engine: rejected (a public endpoint was disallowed).
- PyO3 in-process Python: rejected for this sprint (ties the UI process to Python lifecycle and the GIL; the
  sidecar gives a clean crash boundary).
- A chart library: deferred.

## Consequences and limitations

- Development launch only: the shell finds Python in the repository `.venv`. No packaging, signing or notarization,
  and no Windows runtime support is claimed.
- The Python 3.12 virtual environment is still required at run time (`uv sync --locked`).
- Rules mode uses the existing rule baseline `axiom.rules/0.1` (73/160 exact match on the AI-reviewed validation
  split, EXP-013); that is a measured property of the matcher, not of Studio. Its output always goes to the Guard
  preview and is never executed without confirmation.
- Tests: `tests/test_studio_*.py` (61), Rust unit and sidecar tests (13), frontend tests (30). A desktop-window
  UI test was not automated.

## Revision 1 (2026-11-29, visual correction, PR #18 comment 7255191640)

The owner rejected the first visuals. The mark geometry is now the **recovered original** (two asymmetric paths on a
`0 0 112 88` canvas) held in one checked-in master, `studio/src/brand/axiom-mark.svg`, and read by every consumer; the
first-pass polygons were wrong and are removed. The intro follows the owner's storyboard (curved sweep, two separate
pieces, wordmark after assembly, about 2.05 s). The interface layout, tokens and screens were reworked (contextual
inspector, tree navigation, editorial overview, import sheet with inline errors, data-table explorer, results canvas,
audit-document passport, ordered settings) without changing the bridge, the Guard flow or any engine behaviour.
Details and the locked/proposed distinction: [docs/studio/DESIGN_LOCK.md](../studio/DESIGN_LOCK.md). Still proposed:
wordmark font, finish, timing and all styling; pending the owner's visual review.

## Revision 2 (2026-11-29, STUDIO-002)

Item 11 (AX-01 interface only), the development-launch-only limitation and the intro implementation are superseded by [ADR 0014](0014-studio-packaging-ax01-integration-and-update-contract.md). The bridge, the Guard flow and every engine behaviour are unchanged.
