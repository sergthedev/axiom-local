# STUDIO-005 product research: mature analytical tools and an opportunity matrix

Accessed 2026-11-29 from public documentation only (no sign-up, payment, upload or credentials). The notes paraphrase
what each page describes; nothing was copied, and no layout or asset of these products is reproduced. Patterns are
generic interaction ideas re-expressed in AXIOM's own Obsidian V2 style.

## Products and what they teach

| Product | Source | Pattern observed | Lesson for AXIOM |
|---|---|---|---|
| Posit Positron, Data Explorer | [Summary panel](https://positron.posit.co/data-explorer-summary-panel.html), [Data Explorer](https://positron.posit.co/data-explorer) | Every column gets a small distribution sparkline (histogram or frequency table) and a missing-data bar with a percentage; expanding a column shows summary statistics; hover gives tooltips | Profile a column where the person is already looking (the Inspector), with the distribution and missing share, without running a full analysis |
| jamovi | [User guide](https://jamovi.org/user-manual.html), [Descriptives](https://docs.jamovi.org/analyses/jg_11_descriptive-analyses.html) | Options on the left, results on the right, updated as options change; descriptives can be split by a grouping variable | Keep the result next to its inputs; group comparisons are a first-class descriptive view (AXIOM already has Compare) |
| JASP | [jasp-desktop user guide (GitHub)](https://github.com/quentingronau/jasp-desktop/blob/development/Docs/user-guide/index.md), [Sheffield guide: editing plots](https://sheffield.pressbooks.pub/help4jasp/chapter/exporting-graphs-and-charts-from-jasp/) (secondary) | Per-result menu to retitle, copy and export; tables copy in a publication format; result preferences (decimals, exact p values) | Copy-ready text and clear export actions on each result; AXIOM already has "Copy as text" for Insights and JSON export |
| Tableau | [Data Guide](https://help.tableau.com/current/online/en-us/data_guide.htm), [Explain Data](https://help.tableau.com/current/pro/desktop/en-us/explain_data_basics.htm) | A side panel describes the current view: data points, sort, filters; Explain Data proposes possible explanations for a mark and marks them as possibilities | The Inspector should always describe exactly what is on screen (including a file under review); explanations must be framed as candidates, as AXIOM's hypotheses are |
| Apple Numbers | [Sort data in a table (Mac)](https://support.apple.com/guide/numbers/tanb46cee2b1/mac), [Categories](https://help.apple.com/numbers/mac/6.1/en.lproj/tanb8d90f744.html) | Quick ascending/descending sort from a column; sort rules; categories group rows by a column and sort within groups | A one-click, view-only ordering of groups (by name, mean, median, size) is expected for ranking questions; alphabetical order must follow the language |
| Observable Plot | [Pointer transform](https://observablehq.com/plot/interactions/pointer), [Tip mark](https://observablehq.com/plot/marks/tip) | Details on demand: only the point nearest the pointer gets a tip; at most one tip at a time | Point tooltips for scatter plots are a later candidate; one tip at a time, values from the plotted data only |

## Opportunity matrix

Value: how much it helps the audited workflows. Risk: chance of changing analytical meaning or architecture.

| # | Opportunity (audit ids) | Value | Risk | Decision |
|---|---|---|---|---|
| 1 | Reusable AX-01 status component with honest elapsed time (U01) | High | Low | **Implement** (required by Issue #25) |
| 2 | Plain-language CLARIFY/REJECT reasons, EN and TR (U02) | High | Low | **Implement** |
| 3 | Column chips and a data-aware example in the request field (U03) | High | Low | **Implement** |
| 4 | Column profile in the Inspector from the existing `histogram` service operation (U04) | High | Low (display aid, existing op) | **Implement** |
| 5 | Year columns without thousands separators (U05) | Medium | Low (display only) | **Implement** |
| 6 | Inspector describes the file under review (U06) | Medium | Low | **Implement** |
| 7 | View-only group order with Turkish collation; plural fix (U07, U08) | High | Low (display order only, Core result unchanged) | **Implement** |
| 8 | Results header separators; "Hide Insights" wording; translated Inspector counts (U09, U12, U13) | Medium | Low | **Implement** |
| 9 | Inline Refine outcome with measured time; Insights section index; brand disclosures (U10, U11, U17) | High | Low (no text, number or validator change) | **Implement** |
| 10 | Returning-user Overview: "Continue" and op icons (U14) | Medium | Low | **Implement** |
| 11 | App version in the status bar; state-aware AX-01 mode tooltip (U15, U16) | Low | Low | **Implement** |
| 12 | Cluster membership list by a label column (U19) | High | Medium: new service field | **Backlog** (needs approval: service/Core output) |
| 13 | Missing-row count in the Guard preview (U21) | Medium | Medium: counting before confirmation touches the Guard | **Backlog** (needs approval) |
| 14 | "Reopen the matching file" for saved results (U18) | Medium | Medium: file-identity flow | **Backlog** |
| 15 | Scatter point tooltips (one at a time) | Medium | Low/medium | **Backlog** (chart interaction design) |
| 16 | Log axis for skewed display (U20) | Low | Medium (zero/negative values) | **Backlog** |
| 17 | Typographic minus in numbers (U23) | Low | Medium (copy/paste expectations) | **Backlog** (decision) |
| 18 | Collapsing hypotheses or limitations by default | — | Would hide interpretation safeguards | **Rejected**: limitations stay visible; only navigation is added |
| 19 | Regression line or trend on scatter plots | — | New computed statistic | **Rejected** for STUDIO-005 (new statistical method needs approval) |
