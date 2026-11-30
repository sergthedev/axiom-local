# STUDIO-005 evidence: product excellence pass

Issue #25. Branch `feat/studio-005-product-excellence`, cut from `05bb3e2` (the pinned head of `feat/studio-004-insights`);
the draft PR targets `feat/studio-004-insights`. Status: implemented, tested locally and used again natively on a staged
build. The staged app was **not** installed in `/Applications`; nothing was merged or deleted.

Files in this folder:

| File | Content |
|---|---|
| [UX_AUDIT.md](UX_AUDIT.md) | Native walkthrough of the installed 0.2.0 app and 23 issues (U01–U23), written before any code change |
| [DATA_SOURCES.md](DATA_SOURCES.md) | The two public Turkish datasets (World Bank WDI, Eurostat NUTS 3): sources, licences, hashes; no data committed |
| [MODEL_REQUESTS.md](MODEL_REQUESTS.md) | Predeclared list and monotonic ledger of real AX-01 requests: **5 of 6 used**, reserve unused |
| [R1_REPORT.md](R1_REPORT.md) | Round R1 (owner-approved backlog items and the histogram correctness fix): matrix, before/after, tests, protected hashes, limits |
| [../../research/studio-005-product-research.md](../../research/studio-005-product-research.md) | Six mature products (public docs, cited) and the opportunity matrix that chose what to build |
| [screens/](screens/) | Before (installed 0.2.0) and after (staged STUDIO-005 build) window captures, JPEG, 1440 px |

## How the app was used

Everything below was observed in the **native macOS app**, not a browser: the installed `AXIOM Studio.app` before the
change and a staged build of this branch after it (build record: commit `7939760`, `source_dirty: false`, intro
SHA-256 `3396a837…cf1`, ad hoc signature valid). Each run used a **throwaway HOME** with a copy-on-write clone of the AX-01
pack; the owner's settings, history and data were not read or written. A small pid-scoped Accessibility driver (outside
the repository) pressed real controls, chose items from native menus and typed only while the test copy was frontmost.
Captures are of the test copy's own window only (`screencapture -l`); the capture script refuses while a file panel is
open. Automated frontend tests run in jsdom (Vitest) with a mocked service and worker; they are not native evidence.

## Issue resolution matrix

| Audit id | Problem (short) | Status | Change | Before | After |
|---|---|---|---|---|---|
| U01 | AX-01 said "Ready" while a request ran; three different wordings | **Fixed** | One `Ax01StatusPill` in the Analysis header, Insights and status bar: real `ax01_status` state joined with the request actually dispatched ("Working · proposing a plan / selecting insights"), elapsed seconds from the dispatch time (no progress estimate), one polite live region that never announces the ticking time, static dot under reduced motion | [20](screens/before/20-ax01-thinking.jpg) | [06](screens/after/06-ax01-working.jpg), [12](screens/after/12-insight-refining.jpg) |
| U02 | Raw codes (`missing_column`, `missing_cluster_count`) as the only explanation | **Fixed** | Plain sentence for all 18 CLARIFY/REJECT reasons in EN and TR; the code stays visible as secondary text; a pytest keeps the catalogue equal to `axiom_router.contract` | [22](screens/before/22-rules-result.jpg), [25](screens/before/25-ax01-cluster-proposal.jpg) | [08](screens/after/08-rules-clarify-plain.jpg), [07](screens/after/07-ax01-answer.jpg) |
| U03 | Rules needs exact column names; placeholder names columns that do not exist | **Fixed** | Column chips under the request (one click inserts a name, exactly one space); placeholder built from two numeric columns of the open dataset | [05](screens/before/05-builder-empty.jpg) | [05](screens/after/05-builder-ax01-chips.jpg), [09](screens/after/09-rules-chips-guard-preview.jpg) |
| U04 | No column profile while browsing | **Fixed** | Inspector distribution from the existing service `histogram` operation (20 equal-width bins), valid count and range, labelled "Display histogram … Not a Core result" | [04](screens/before/04-column-inspector.jpg) | [03](screens/after/03-explorer-years-column-profile.jpg) |
| U05 | Years shown as 1,990 | **Fixed** | Display rule: integer values in a column whose name says year/yıl/yil print without grouping; data and Core unchanged | [03](screens/before/03-dataset-explorer-macro.jpg) | [03](screens/after/03-explorer-years-column-profile.jpg) |
| U06 | Inspector showed the previous dataset during a file review | **Fixed** | "File under review" section: file, size, sampled records, columns, readiness | [09](screens/before/09-import-provinces.jpg) | [02](screens/after/02-import-review-inspector.jpg) |
| U07 | Groups in code-point order (İstanbul last); no ranking order | **Fixed** | View-only order (Name, Mean, Median, Size) for chart and table, locale collation, note "Display order only. The Core result and its hash are unchanged."; tests check that the result object is never reordered in place and that no service call is made; natively the Result SHA-256 `ee8ab7ede3…d21072` is the same in both orders | [10](screens/before/10-results-compare.jpg), [16](screens/before/16-results-compare-tr-light.jpg) | [14](screens/after/14-compare-order-mean.jpg), [15](screens/after/15-compare-tr-name-order.jpg) |
| U08 | "12 group" | **Fixed** | Plural messages (EN "12 groups", TR "12 grup") | [10](screens/before/10-results-compare.jpg) | [14](screens/after/14-compare-order-mean.jpg) |
| U09 | Results context wrapped with a leading "·" | **Fixed** | Provenance on its own line, inline separators | [07](screens/before/07-results-relate.jpg) | [10](screens/after/10-results-relate-header.jpg) |
| U10 | Refine outcome only at the bottom of the section | **Fixed** | Outcome next to the button with the measured time and a plain reason, `role="status"` | [23](screens/before/23-insight-refining.jpg), [24](screens/before/24-insight-refined.jpg) | [13](screens/after/13-insight-outcome-inline.jpg) |
| U11 | Insights was one long column | **Fixed** | Section index with counts (jump links); limitations stay expanded | [08](screens/before/08-insights-long.jpg) | [11](screens/after/11-insights-index.jpg) |
| U12 | "Show Insights on Results: Off" read like a status | **Fixed** | "Hide Insights" with the hint "Turn them back on in Settings." | — | (unit test) |
| U13 | Inspector counts untranslated in Turkish | **Fixed** for the count labels | i18n keys for used, excluded, total, eligible, groups | — | [15](screens/after/15-compare-tr-name-order.jpg) ("Toplam", "Grup") |
| U14 | Returning user saw the first-run Overview | **Fixed** | "Welcome back." with a primary "Continue: <latest result>" and operation icons | [17](screens/before/17-overview-returning-tr.jpg) | [16](screens/after/16-overview-returning-tr.jpg), [17](screens/after/17-continue-saved-result.jpg) |
| U15 | Status bar showed the Core package version `axiom 0.0.0` | **Fixed** | "AXIOM Studio 0.2.0" from the bundle's build record; Core version in the tooltip | [01](screens/before/01-overview-first-run.jpg) | [01](screens/after/01-overview-first-run.jpg) |
| U16 | AX-01 mode tooltip said "install and load a pack first" while Ready | **Fixed** | State-aware tooltip | — | [05](screens/after/05-builder-ax01-chips.jpg) (tooltip visible) |
| U17 | Browser-default disclosure triangles | **Fixed** | Shared brand chevron, rotation without transition under reduced motion | [24](screens/before/24-insight-refined.jpg) | [07](screens/after/07-ax01-answer.jpg), [11](screens/after/11-insights-index.jpg) |
| U18 | Saved result: plot unavailable, passport disabled without a reason | Backlog | Needs a "reopen the matching file" flow | | |
| U19 | No cluster membership list | Backlog | Needs a new service field (approval) | | |
| U20 | Skewed population axis | Backlog | Log display needs care with zero/negative values | | |
| U21 | Guard preview does not say how many rows will be excluded | Backlog | Counting before confirmation touches the Guard (approval) | | |
| U22 | Exploratory adapter answers (wrong-kind Compare, CLARIFY despite "4 kümeye") | Out of scope | No training or adapter change; recorded in the ledger | | |
| U23 | Hyphen-minus in negative values | Backlog | Copy/paste and parsing expectations need a decision | | |

17 of 23 fixed, 5 in the backlog, 1 out of scope (model quality).

## Workflow effort (native, measured on the staged build)

| Task | Before (installed 0.2.0) | After (staged build) |
|---|---|---|
| Put two column names into a Rules request | Switch to the Dataset tab, read the names, return, type them | 2 chip clicks, no tab switch ([09](screens/after/09-rules-chips-guard-preview.jpg)) |
| Rank regions by mean GDP per capita | Not possible in the app | 1 click (Mean) |
| See a column's distribution | Not available | The same click that selects the column |
| Learn what "Refine with AX-01" did | Scroll to the end of the section (about 1,600 pt) | 0 scrolls; inline, with the time |
| Resume the latest result after relaunch | 1 click on the third list item | 1 click on the primary "Continue" button; result shown 0.25 s after the press (Accessibility polling, not a benchmark) |
| Understand a CLARIFY answer | Read a raw code | Read one sentence; code kept as secondary text |

## Verification

| Check | Result |
|---|---|
| `uv run pytest` | **918 passed** (was 916; 2 new: reason catalogue equals the router contract) |
| `ruff check`, `ruff format --check` | clean |
| Frontend `lint`, `typecheck`, `vitest run`, `build` | **114 tests passed** (was 98; 16 new in `studio005.test.tsx`, the Insights cancel test updated to the shared status); lint, typecheck and production build clean |
| `cargo test --locked` | 15 passed (unchanged; no new operation, the allow-list is unchanged) |
| Staged build (`build_app.py --zip`) | arm64, 249 MB, ad hoc signature valid, no build paths embedded, zip SHA-256 `02ee0634…c861`; intro hash checked by the build against the locked manifest |
| Native use of the staged build | All 17 fixes above observed; 17 after-captures |

New frontend tests cover: display helpers (year detection, cell format, group order with Turkish collation, analytic
column preference), Explorer year cells, the column-profile service call parameters, the file-under-review Inspector,
Builder defaults, chips and placeholder, the plain CLARIFY reason, one live region for the status pill with the elapsed
time hidden from assistive technology and the static dot, Compare order without any service call and with the Core
result unchanged, the provenance line, Overview Continue versus first run, and the status-bar version.

## Model requests

5 of the 6 allowed, through the normal UI only, on public data, each Guard preview read by hand, automatic Insights off;
see [MODEL_REQUESTS.md](MODEL_REQUESTS.md). Requests 4 and 5 repeat 1 and 2 on the new build and gave the same outcomes
(Guard rejection `wrong_column_kind`; insight selection failed validation, deterministic fallback). That is expected
with an unchanged model, adapter, prompts and validator and says nothing about accuracy. The reserve was not used.

## Preserved

Intro video (SHA-256 `3396a837640a223e2fd24eec88763aeb22aaaafa391ffbb8cb389742b8c29cf1`, unchanged, recorded in the build
record), brand tokens and mark, `src/axiom` (Core), `src/axiom_router` (contract read only by the new test), the Guard
path, the planner and insight prompt contracts and hashes, the Insights validator and the facts/hypotheses split,
model and adapter files, the offline worker, Settings and storage formats. No new dependency, font or icon set
(existing `lucide-react` icons only). The Relate result on the macro dataset has the same result hash before and after
(`47c2b40a…b3d9a7`).

## Design decisions

- **Honest time, no progress bar.** The worker reports no progress, so a bar would be invented. The pill shows elapsed
  seconds from the moment the interface dispatched the request, and the state comes only from `ax01_status`.
- **Explain, never repair.** Plain reasons tell the person what to change; nothing reinterprets or retries a request,
  and the Guard rejection still means nothing ran.
- **Display aids are labelled as such.** The column histogram and the group order change what is shown, never a
  result, a hash or a Passport, and each says so on screen.
- **Navigation, not hiding.** Insights got an index; hypotheses and limitations were not collapsed (rejected in the
  opportunity matrix because it would weaken interpretation safeguards).
- **No new architecture.** Everything uses existing service operations; items that need new service output or Guard
  changes went to the backlog. Hence no new ADR.

## Found during the after-run (not fixed; backlog)

- The Inspector still shows "First steps" to a returning user on the Overview.
- Core limitation strings in the Inspector (for example "group 'İstanbul' has fewer than 5 valid values") stay English
  in the Turkish UI; they come from the Core result, so translating them needs a decision about Core messages.
- The relaunch-to-workspace time of 20 s in the harness log is an artefact of the harness waiting for an English label
  in a Turkish UI; it is not an app measurement.

## Limitations

- One Mac (Apple Silicon, 16 GB), one person driving, two public datasets. Click counts and times are observations of
  this walkthrough, not a usability study or a benchmark.
- On this 16 GB machine a second running copy of the app with a loaded model triggered the AX-01 resource guard
  during the before-run; the after-run was made while the owner's copy had no model loaded.
- The economic data were used to exercise the product only; nothing here is a claim about the Turkish economy.
