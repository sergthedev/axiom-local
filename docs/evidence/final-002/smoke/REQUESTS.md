# AX-01 smoke-test requests (exact text, outcome as observed)

Synthetic data only (`synthetic_regions.csv`, SHA-256 `4f39a4f3...6fd4ad`; request 10 used the invented
`demo_turkiye_ornek.csv`). Each request was sent once, greedy decoding, `max_new_tokens` 256, no retry, no repair.
The expectation was written before the run: the operation, columns and method named in the request. "Correct" means the
Guard preview matched that expectation exactly. Nothing here is an accuracy estimate.

| # | Language | Request | Expected | Observed (Guard / answer) | Result |
|---|---|---|---|---|---|
| 1 | en | Is there a linear relationship between education_years and gdp_per_capita? Use Pearson correlation. | Relate, Pearson, education_years x gdp_per_capita | PLAN: Relate, X education_years, Y gdp_per_capita, pearson (plan SHA-256 `215923a390...e49329`); confirmed, r = 0.906215, 145 of 150 rows | correct |
| 2 | tr | education_years ile gdp_per_capita arasındaki Pearson korelasyonunu hesapla. | same | same plan SHA-256 as #1; discarded without running | correct |
| 3 | en | Compute the Spearman rank correlation between unemployment_rate and household_income. | Relate, Spearman, unemployment_rate x household_income | PLAN: spearman, 142 of 150 rows (`63b4f98d90...93715d`); confirmed, rho = -0.566 | correct |
| 4 | tr | unemployment_rate ve household_income arasındaki Spearman sıra korelasyonunu hesapla. | same | same plan SHA-256 as #3; discarded | correct |
| 5 | en | Compare household_income across macro_region. | Compare, group macro_region, measure household_income | PLAN: Compare (`ed580c6808...534794`), 5 groups; confirmed | correct |
| 6 | tr | macro_region gruplarına göre household_income değerlerini karşılaştır. | same | same plan SHA-256 as #5; discarded | correct |
| 7 | en | Cluster the regions into 3 groups using gdp_per_capita and unemployment_rate. | Cluster, k = 3, the two features | CLARIFY, reason `invalid_parameter` | **failed** |
| 8 | tr | gdp_per_capita ve unemployment_rate ile bölgeleri 3 kümeye ayır. | same | CLARIFY, reason `missing_cluster_count` (the request states 3) | **failed** |
| 9 | en | Cluster the regions in 3 clusters using gdp_per_capita and unemployment_rate. (the app's own suggested wording, asked after #7 and #8 failed; not an independent trial) | same | CLARIFY, reason `invalid_parameter` | **failed** |
| 10 | tr | bölge gruplarına göre gelir değerlerini karşılaştır. (Turkish column names `bölge`, `gelir`) | Compare, group bölge, measure gelir | CLARIFY, reason `column_not_found` | **failed** |

6 correct plans, 4 clarification answers where a plan was expected. Request-to-ready latency was about 1-2 s per request
(the UI timer showed 1175 ms for #9). No failing request was replaced by Rules mode. K-means was run through the manual
route (defaults k = 3, features gdp_per_capita and unemployment_rate, seed 42) and its Passport replayed with an exact
match.

An earlier first load attempt was stopped by the isolation sandbox I had put around the app (it blocked `/bin/ps`, the
resource probe, so the app's guard failed closed with `resource_violation` while the model was loading). That sandbox
was dropped; no request had been sent. A later accidental launch of the app against the real profile is described in
the main report.
