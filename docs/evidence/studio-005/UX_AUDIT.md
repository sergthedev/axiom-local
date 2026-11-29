# STUDIO-005 UX audit (written before any code change)

**Build used:** the installed canonical app `/Applications/AXIOM Studio.app`, version 0.2.0, commit `f358674` (STUDIO-004), opened
through Launch Services (`open -n`) with an **isolated, disposable home folder** (`HOME` set to a throwaway folder outside the
repository). The owner's settings, history and data folder were not read or written. The AX-01 pack in the throwaway store
is a copy-on-write clone installed with `studio/scripts/install_model_pack.py --data-dir` (source pack read only).

**How the app was used (native, not synthetic DOM clicks).** A small pid-scoped macOS Accessibility driver (kept outside the
repository) pressed real controls through `AXUIElementPerformAction(AXPress)`, chose popup items from the native menus, set the
macOS open panel's Go-to field and sent keystrokes with `CGEvent` only while the test copy was frontmost (it aborts
otherwise). Screenshots use `screencapture -l <window id>` on the test copy's own window only. Accessibility and Screen
Recording were already granted to the host application; no permission was changed. One capture accidentally included the
file panel (it listed folder names in the home folder); it was deleted at once and the capture script now refuses while a
file panel is open. Everything below was observed in this way unless marked otherwise.

**Data (public, sourced; see [DATA_SOURCES.md](DATA_SOURCES.md)).** `turkiye_macro_wdi_1990_2024.csv` (World Bank WDI, 35
years, 6 indicators, 1 missing value) and `turkiye_provinces_nuts3_2024.csv` (Eurostat, 81 provinces, NUTS-1 region names
with Turkish letters, population and GDP per capita).

**Model requests in this phase:** 3 of the 6 allowed, see [MODEL_REQUESTS.md](MODEL_REQUESTS.md).

## Personas and workflows run

| Persona | Workflow (all on the installed app) | Interactions to the goal | Observed latency |
|---|---|---|---|
| First-time student (English, then Turkish) | Overview, Open CSV (native panel), schema review, Explorer, Analysis (Relate, Pearson, inflation × growth), Guard preview, Run, Results, Insights | 9 to the first result (1 open, 2 in the file panel, 1 confirm, 1 "Build an analysis", 2 to pick X, 1 review, 1 run) | panel to schema review 0.37 s; confirm to Explorer 0.16 s; Run to Results under 0.1 s |
| First-time student, AX-01 | Analysis, AX-01 mode, Turkish question, Guard rejection, Rules mode with the same text | 3 to a model answer | 1.49 s model answer (app-reported) |
| Experienced analyst | Open provinces file, Compare (GDP per capita by NUTS-1 region) with ⌘↵, Cluster (population × PPS per capita), Passport, replay in a fresh process, Settings (Turkish, light theme) | Compare 6, Cluster 6, Passport 1, replay 1 | Compare run 0.13 s; Cluster run 0.21 s; replay < 1 s |
| Experienced analyst, AX-01 | Turkish clustering request "… 4 kümeye ayır" | 3 | 1.09 s (app-reported), answered CLARIFY |
| Returning user | Quit (⌘Q), relaunch the same store, Overview, reopen a saved result, Refine with AX-01, reopen the dataset | 1 to a saved result | intro 3.4 s then workspace; saved result about 1 s |
| Cancellation and recovery | Discard plan, Cancel import, Guard rejection, Rules clarify, AX-01 stopped by the resource guard (memory pressure from a second running copy) | — | — |

## What works and should stay

- The explicit schema review (encoding, delimiter, decimal mark, per-column type) and "nothing is computed until you confirm".
  Turkish letters (İstanbul, Tekirdağ, Çanakkale, Güneydoğu Anadolu) were read and displayed correctly.
- The Guard preview: proposer, operation, column ids and types, parameters, missing-value policy, dataset and plan hashes,
  single use and 15-minute validity. It scrolls into view by itself. Nothing ran without the confirm click.
- Results are immediate and honest: "35 of 35 rows used", "A correlation does not establish causation", plot points
  labelled as display data derived from the loaded dataset.
- Compare box plot with n per group and the small-group cautions; the cluster table in original units; the plot-axes picker.
- Passport replay in a fresh process with criterion-by-criterion verdicts; "Not run" and "Not applicable" are explicit.
- The AX-01 resource guard did its job: with a second copy of the app holding the model on a 16 GB Mac, loading stopped with
  "exceeded a memory or system limit" and Manual and Rules kept working. Nothing retried automatically.
- Insights: the facts/hypotheses split is clear ("Computed" versus "Hypothesis, not a finding"), every number has an
  evidence link, and the fallback after a failed AX-01 validation was deterministic and labelled.
- Turkish UI coverage is nearly complete, the light theme is consistent, tabs for datasets and results are useful.

## Issues

Severity: **P0** blocks or misleads; **P1** costs time or trust in a common workflow; **P2** polish.

| ID | Screen | Reproduce | Impact | Sev | Expected | Proposed fix |
|---|---|---|---|---|---|---|
| U01 | Analysis (AX-01), status bar, Insights | Ask AX-01; look at the chip next to the title and the status bar while the answer is pending | Both say **Ready** while a request is running; Insights says "AX-01 is selecting…" in its own words; the status bar never shows that AX-01 is working on an insight | P1 | One status, tied to the real state and to the request actually in flight, with elapsed time | A reusable AX-01 status component (states from `ax01_status` plus the dispatched request), honest elapsed seconds (no fake progress), `aria-live` announcing state changes only, reduced-motion alternative |
| U02 | Analysis, Rules and AX-01 answers | Rules with "Enflasyon ile ekonomik büyüme arasında bir ilişki var mı?"; AX-01 with "… 4 kümeye ayır" | The alert shows the raw codes `missing_column`, `missing_cluster_count`, and a "status / clarify" table: a student cannot tell what to do next | P1 | A plain sentence in the current language that says what is missing and how to ask | A catalogue of all 18 CLARIFY and REJECT reasons (EN and TR, kept in sync with `axiom_router.contract` by a test); the code stays visible as secondary text |
| U03 | Analysis, request field | Rules needs exact column names; the placeholder suggests `education_years` and `gdp_per_capita`, which are not in either dataset | The person has to switch to the Dataset tab to copy names; the example is misleading | P1 | The real column names one click away; an example built from this dataset | Column chips under the request that insert a name; a placeholder built from two numeric columns of the active dataset |
| U04 | Dataset Explorer, Inspector | Select a column header | The Inspector shows only id, type and missing count. The service already has a `histogram` operation that nothing in the Explorer uses | P1 | A quick column profile (distribution, range, valid count, distinct values) while browsing | Column profile in the Inspector using the existing service `histogram` (20 equal-width bins, numpy in the service; labelled as a display aid, not a Core result) |
| U05 | Dataset Explorer | Open the macro dataset | Years appear as **1,990 … 2,024** (thousands separator) | P1 | Years read as 1990 | Display rule: integer values of a column whose name says year (year, yıl, yil) are shown without grouping (display only; the dataset and Core are unchanged) |
| U06 | Import review, Inspector | Open a second file while one is loaded | The Inspector keeps showing the **previous** dataset and its selected column during the schema review | P1 | The Inspector describes the file being reviewed | Inspector section for the draft (file, size, sampled records, columns, needs-choice state) |
| U07 | Results, Compare | Compare GDP per capita by NUTS-1 region | Groups are in code-point order, so **İstanbul is last**; no way to order by mean or median for a ranking question | P1 | Turkish-aware alphabetical order and a view-only sort | Display-order control (Name, Mean, Median, Size) for the chart and table with locale collation; labelled "display order only" |
| U08 | Results, Compare | Same | Card header says "12 group" | P2 | "12 groups" / "12 grup" | Plural message |
| U09 | Results header | Any result in an 1360-pt window | The context line wraps and starts with a lone "·" ("· Computed by the deterministic engine · Computed in 0.0014 s") | P2 | Separators only between items on the same line | Inline separators instead of `::before` on wrapped flex items |
| U10 | Results, Insights | Press "Refine with AX-01" | The outcome (for example "AX-01's answer could not be validated") appears only at the very bottom of a 1,600-pt section; at the button nothing says what happened or how long it took | P1 | Feedback where the action was taken | Inline outcome next to the button (reason in plain words, measured wall time) with `role="status"` |
| U11 | Results, Insights | Any result | One long column of text (observations, four hypotheses, context, four limitations, four next steps); no overview | P1 | Scannable structure; facts first; nothing hidden that guards interpretation | Section index with counts (jump links) at the top; consistent disclosure styling; limitations stay expanded |
| U12 | Results, Insights | Bottom of the section | "Show Insights on Results: Off" reads like a status, not an action | P2 | A clear action | "Hide Insights" (re-enable in Settings) |
| U13 | Inspector on Results | Turkish UI | Observation labels stay English: used, excluded, total, eligible, groups | P2 | Translated | i18n keys for the counts |
| U14 | Overview | Relaunch with three saved results | Still "Explore your data." and "First steps" as on the first run; the latest result is the third item down | P1 | A returning user resumes in one click | When history exists: "Welcome back." with "Continue: <latest result>" and op-specific icons in the list |
| U15 | Status bar | Any screen | Shows `axiom 0.0.0` (the Core package version), not the app version 0.2.0 | P2 | App version first | "AXIOM Studio 0.2.0" from the bundle's build record, Core version in the tooltip |
| U16 | Analysis, AX-01 mode tooltip | Hover the AX-01 mode button with the model Ready | Tooltip still says "Optional: install and load a pack first" | P2 | Tooltip that matches the state | State-dependent tooltip |
| U17 | Disclosures | "Context (optional)", "Evidence e1", "What AX-01 received" | Browser default ▶ triangles, unlike the rest of the brand | P2 | Brand-consistent disclosure | Shared chevron style with rotation (reduced motion: no transition) |
| U18 | Results | Reopen a saved result | Plot unavailable ("dataset not open"), Create passport disabled without saying why | P2 | Say why and offer the way back | Backlog: needs a "reopen matching file" flow; tooltip for the disabled passport button |
| U19 | Results, Cluster | Cluster provinces | No way to see which provinces are in which cluster | P1 | Membership list by a label column | Backlog: the service returns only plot points; listing members needs a new service field (architecture change) |
| U20 | Results, Cluster | Population is highly skewed | Points crowd in one corner | P2 | Optional log axis for display | Backlog (display transform; needs care with zero/negative values) |
| U21 | Guard preview | Relate preview | Says rows with missing values are excluded, but not how many | P2 | "35 rows, 0 excluded" before running | Backlog: needs a counting step in the service before confirmation |
| U22 | AX-01 answers | Requests 1 and 3 | The exploratory adapter proposed a wrong-kind Compare and asked for a cluster count it had been given | — | (model quality, not UX) | Out of scope: no training or adapter change in STUDIO-005; recorded in the ledger only |
| U23 | Results, Relate | Look at the headline | Negative values use a hyphen-minus (-0.218758) | P2 | Typographic minus | Backlog: affects copy/paste and number parsing expectations; needs a decision |

Latencies are wall-clock observations of the UI (Accessibility polling at 100 ms), not benchmarks.
