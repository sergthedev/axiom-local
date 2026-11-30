# STUDIO-005 model request ledger

Budget (Issue #25, section 4): **at most 6 real AX-01 generation requests in total** for STUDIO-005, counting failed
attempts, timeouts, cancels after dispatch, warm-ups and retries. Loading the model is not a generation request (the
worker generates no text while loading; see `docs/studio/INSTALL.md`). Every request goes through the normal app UI
path, on public data only (the two sourced datasets in [DATA_SOURCES.md](DATA_SOURCES.md)), with the Guard preview
reviewed by hand before any confirmation. Automatic Insights stay off (`insights_auto_model` false, the default).
No command-line side channel, no retries to pick a better answer, no accuracy claim. All automated tests mock the
worker.

## Predeclared list (written before the first request)

| # | Phase | App | Purpose | Input (public data only) |
|---|---|---|---|---|
| 1 | before | installed 0.2.0, isolated store | Planner request, first-time student persona | macro dataset, Turkish question about inflation and growth |
| 2 | before | installed 0.2.0, isolated store | "Refine with AX-01" on the result of #1 | the result of #1 |
| 3 | before | installed 0.2.0, isolated store | Planner request, analyst persona | provinces dataset, Turkish question about grouping provinces |
| 4 | after | staged STUDIO-005 build, isolated store | Planner request, same wording as #1 (status component and Guard flow) | macro dataset |
| 5 | after | staged STUDIO-005 build, isolated store | "Refine with AX-01" on the result of #4 | the result of #4 |
| 6 | reserve | either | Used only if a request above could not be dispatched for a non-model reason; never to re-ask for a better answer | as declared at the time |

## Ledger (monotonic; one row per dispatched request)

| # | Purpose | Dispatched (UTC) | Source | Result type | Latency | Validation / fallback / cancel | Remaining |
|---|---|---|---|---|---|---|---|
| 1 | Planner, first-time student persona (predeclared #1) | 2026-11-29T19:01:12Z | Analysis, AX-01 mode, Turkish request "Enflasyon ile ekonomik büyüme arasında bir ilişki var mı?" on the macro dataset, installed 0.2.0, isolated store | Candidate parsed (`compare`, group_by `c3`, measure `c2`); rejected by the Guard: `semantic_invalid` / `wrong_column_kind` | 1486 ms (app-reported) | No plan, nothing confirmed or run, no retry | 5 |
| 2 | Insight selection, "Refine with AX-01" (predeclared #2) | 2026-11-29T19:02:56Z | Results, Insights, Turkish, on the reopened saved Relate result (cpi_inflation_pct × gdp_growth_pct, built manually after #1 was rejected; deviation from "the result of #1", which produced no result) | Deterministic fallback; app note "AX-01 yanıtı doğrulanamadı" (the selection failed validation) | Not shown by the app; under 60 s by the harness wait | Validation failed, deterministic document shown, no retry | 4 |
| 3 | Planner, experienced analyst persona (predeclared #3) | 2026-11-29T19:04:33Z | Analysis, AX-01 mode, Turkish request "İlleri nüfus ve kişi başı GSYH (PPS) değerlerine göre 4 kümeye ayır." on the provinces dataset, installed 0.2.0, isolated store | `CLARIFY`, reason `missing_cluster_count` (although the request names 4 clusters) | 1090 ms (app-reported) | No plan, nothing run, no retry | 3 |
| 4 | Planner, same wording as #1 (predeclared #4) | 2026-11-30T14:25:18Z | Analysis, AX-01 mode, the same Turkish request as #1 on the macro dataset, staged STUDIO-005 build, fresh isolated store | Rejected by the Guard: `semantic_invalid` / `wrong_column_kind` (same outcome as #1; no model or adapter change in STUDIO-005) | 1646 ms (app-reported) | No plan, nothing confirmed or run, no retry | 2 |
| 5 | Insight selection, "Refine with AX-01" (predeclared #5) | 2026-11-30T14:26:47Z | Results, Insights in Turkish, on the Relate result (cpi_inflation_pct × gdp_growth_pct) built with Rules and the column chips after #4 was rejected (same deviation as #2: #4 produced no result) | Deterministic fallback; inline note "AX-01's answer could not be validated, so the deterministic summary is shown (2.0 s)." | 2.0 s (measured by the app, new in STUDIO-005) | Validation failed, deterministic document shown, no retry | 1 |

**Reserve #6 was not used.** Total real generation requests in STUDIO-005: **5 of 6**. Loading the model at app start
is not a generation request. The before and after results of #1/#4 and #2/#5 match, as expected with an unchanged model,
adapter, prompt contract and validator; they say nothing about model accuracy.

**Round R1 (2026-11-30):** zero real generation requests. The reserve was not used and no model pack was installed in the
throwaway homes used for native checks. The ledger stays at **5 of 6**.
