# STUDIO-004 evidence: AX-01 Insights

Issue #23. Draft PR targeting `feat/studio-003-canonical-app` (PR #22). Decision record:
[ADR 0015](../../decisions/0015-ax01-insights.md). Status: implemented and tested locally; the staged app has
**not** been installed (replacing `/Applications/AXIOM Studio.app` needs the owner's approval).

## What was built

An **Insights** section on the Results screen for all four operations (Inspect, Relate, Compare, Cluster):

| Section | Content | Source |
| --- | --- | --- |
| Headline | one line stating the main computed numbers | Core values through templates |
| Observations ("Computed") | typed evidence facts, each with an expandable evidence record (id, path into the result, exact values) | Core result |
| Possible explanations ("Hypothesis, not a finding") | conditional hypotheses whose applicability rule holds for this result; economic ones only with explicit context | curated catalogue |
| What this cannot tell you | limitations of the operation and of this text | curated catalogue |
| Recommended next analyses | supported operations that fill the Analysis form (never run); unsupported designs listed as future research | curated catalogue |

English and Turkish come from the same structure; the language follows the application language and can be
switched inside the panel. The person can give **context** (a closed list of eight column meanings) to unlock
domain hypotheses. A **Refine with AX-01** button asks the loaded model to select and order the items.

## What the model does and does not do

- It receives, only when asked (or when "Ask AX-01 automatically" is switched on, default **off**), the evidence
  ids, kinds, column names, the aggregate Core values of that result and the candidate ids. Never rows, file
  paths, dataset identity or the Passport.
- It may only return ids from those lists (`axiom.insight.candidate/1`). It writes no sentence and no number.
- Every failure (not loaded, busy, timeout, crash, malformed or out-of-list answer, cancel) gives the
  deterministic document with a stated reason. Nothing is repaired or retried.
- **No live model inference was run for this task** (the earlier 8-request smoke budget was spent in STUDIO-002).
  Whether AX-01's selection is better than the deterministic default is unmeasured. Automated tests use the
  labelled FAKE worker only.

## Verification (local, one machine)

| Check | Result |
| --- | --- |
| Core/Python suite (`uv run pytest`) | 916 passed (was 850; 66 new) |
| `ruff check` / `ruff format --check` | clean |
| Frontend `lint`, `typecheck`, `vitest run`, `build` | 98 tests passed (was 87; 11 new); lint, typecheck and production build clean |
| Rust `cargo test --locked` | 15 passed (unchanged; the allow-list test covers the three new operations) |
| Native self-test of the staged app (throwaway HOME, full mode) | passed, 17 steps including the new Insights step (English and Turkish headline from the real packaged Core, no model request); [report](native/staged-app-selftest-full.json) |

New tests: `tests/test_insights.py` (facts for all four operations, number grounding, bilingual completeness,
determinism, undefined and edge cases, catalogue and context rules, strict candidate validation, injection,
what the model sees), `tests/test_insights_service.py` (operations through the real service with the FAKE worker:
fallbacks, timeout, crash, cancel, planner priority, busy, hash and Passport invariance, saved results,
settings, and the real worker's purpose-specific prompt hash in a child process) and
`studio/src/test/insights.test.tsx` (panel states, stale responses, context, prefill, settings, Turkish).

Number grounding is tested mechanically: for every fact of every operation in both languages, each numeric token
of the sentence must equal a display form of a value stored in that fact (plus a short list of template literals
such as the 0.1/0.3/0.5/0.8 strength bands). This proves no number is invented in the templates; it does not prove
the statistical *interpretation* is appropriate for every dataset.

## Preserved

Intro video SHA-256 `3396a837640a223e2fd24eec88763aeb22aaaafa391ffbb8cb389742b8c29cf1` (unchanged; the build
metadata records it), Settings fix, automatic model loading, the canonical single-app architecture, the planner
prompt and its pinned hash, the Guard path, result and Passport hashes (a test compares them before and after).

## Limitations

- The hypothesis catalogue and templates are prose written for this change. The Turkish text has not been
  reviewed by a native-speaking economist or statistician. The catalogue is deliberately small.
- Strength words ("weak", "strong") use conventional rule-of-thumb bands and are labelled as such; no
  significance test, confidence interval or forecast is computed anywhere in the layer.
- Large results are bounded (24 columns, 12 groups, 12 clusters in the text); the text says when it is truncated.
- The AX-01 cache is in memory per session. The insight is not saved with the result and not exported.
- Windows is not addressed (the model is macOS Apple Silicon only; the deterministic layer is platform neutral).

## Deterministic samples

The following were produced by the deterministic layer from the Core results of the synthetic example dataset
(`examples/synthetic_regions.csv`), with the context noted in each heading. **No model was involved.** They are
samples of the product's output, not evaluation results.

#### relate · EN (deterministic, context: education_years=education, gdp_per_capita=output_per_capita)

**education_years and gdp_per_capita: Pearson correlation 0.906, very strong positive**

Observations (computed by the Core):

- Pearson correlation between education_years and gdp_per_capita: 0.906 (based on 145 of 150 rows).
- The association is positive (higher education_years goes with higher gdp_per_capita in this sample) and very strong by a conventional rule of thumb (|coefficient| under 0.1 negligible, 0.1 to 0.3 weak, 0.3 to 0.5 moderate, 0.5 to 0.8 strong, above 0.8 very strong). That rule depends on the field and is not a significance test.
- 5 rows were left out because of missing values: 5 missing only education_years, 0 missing only gdp_per_capita, 0 missing both.

Hypotheses (not findings):

- Given your context (an education column and an output or income column), one hypothesis to test is a human-capital channel: more skilled workers may be more productive and earn more. The same pattern could also arise because richer places can afford more education, so the direction is open.
- A third factor related to the columns involved could produce this pattern without a direct effect between them (confounding). Candidates are factors that differ across rows and are not part of this analysis.
- The influence could run the other way, or in both directions at once (reverse causality, simultaneity). This analysis cannot tell the direction apart.
- Rows left out because of missing values may differ systematically from the rest. If so, the result describes the complete rows, not all rows.

Limitations:

- This text explains results the Core already computed; it does not verify them and it is not a statistical test. Explanations below are hypotheses to test, not findings.
- Everything refers to this sample of rows. No significance test, confidence interval, forecast or causal estimate was computed.
- A correlation coefficient does not establish causation, and it does not say which variable influences the other.
- Pearson measures linear association only; Spearman measures monotonic association on ranks. A coefficient near zero does not mean the variables are independent, and a high one can be driven by a few extreme rows.

Next analyses:

- Run the other correlation method on the same two columns to see whether a linear and a rank-based reading agree.
- Inspect both columns separately (counts, missing values, mean, median, range) before relying on the coefficient.
- Compare the second column across the groups of a text column to see whether the pattern could be a group effect.
- Testing a causal explanation needs a design this product does not provide (for example regression that adjusts for other factors, changes over time, or an experiment). That is future research, not something available here.

#### relate · TR (deterministic, context: education_years=education, gdp_per_capita=output_per_capita)

**education_years ve gdp_per_capita: Pearson korelasyonu 0,906, çok güçlü pozitif**

Observations (computed by the Core):

- education_years ile gdp_per_capita arasındaki Pearson korelasyonu: 0,906 (150 satırın 145 tanesine dayanır).
- İlişki pozitif (bu örnekte education_years yükseldikçe gdp_per_capita de yüksek) ve alışılmış bir pratik kurala göre çok güçlü (|katsayı| 0,1 altı ihmal edilebilir, 0,1-0,3 zayıf, 0,3-0,5 orta, 0,5-0,8 güçlü, 0,8 üstü çok güçlü). Bu kural alana göre değişir ve bir anlamlılık testi değildir.
- 5 satır eksik değerler nedeniyle dışarıda kaldı: yalnızca education_years eksik 5, yalnızca gdp_per_capita eksik 0, ikisi de eksik 0.

Hypotheses (not findings):

- Verdiğiniz bağlama göre (bir eğitim sütunu ve bir üretim ya da gelir sütunu), sınanacak bir hipotez beşeri sermaye kanalıdır: daha nitelikli çalışanlar daha verimli olabilir ve daha çok kazanabilir. Aynı örüntü, zengin yerlerin eğitime daha çok kaynak ayırabilmesinden de doğabilir; bu yüzden yön açıktır.
- İlgili sütunlarla ilişkili üçüncü bir etken, aralarında doğrudan bir etki olmadan bu örüntüyü doğurabilir (karıştırıcı etken). Adaylar, satırlar arasında farklılaşan ve bu analizde yer almayan etkenlerdir.
- Etki ters yönde ya da aynı anda iki yönde işliyor olabilir (ters nedensellik, eşanlılık). Bu analiz yönü ayırt edemez.
- Eksik değerler nedeniyle dışarıda kalan satırlar diğerlerinden sistematik olarak farklı olabilir. Öyleyse sonuç tüm satırları değil, eksiksiz satırları betimler.

Limitations:

- Bu metin Core'un zaten hesapladığı sonuçları açıklar; onları doğrulamaz ve bir istatistiksel test değildir. Aşağıdaki açıklamalar sınanacak hipotezlerdir, bulgu değildir.
- Her şey bu satır örneği için geçerlidir. Anlamlılık testi, güven aralığı, tahmin veya nedensel etki hesaplanmadı.
- Bir korelasyon katsayısı nedensellik kanıtlamaz ve hangi değişkenin diğerini etkilediğini söylemez.
- Pearson yalnızca doğrusal ilişkiyi, Spearman sıralar üzerinde tekdüze (monoton) ilişkiyi ölçer. Sıfıra yakın bir katsayı bağımsızlık demek değildir; yüksek bir katsayı birkaç uç satırdan kaynaklanabilir.

Next analyses:

- Doğrusal ve sıra tabanlı okumaların uyuşup uyuşmadığını görmek için aynı iki sütunda diğer korelasyon yöntemini çalıştırın.
- Katsayıya güvenmeden önce iki sütunu ayrı ayrı inceleyin (sayılar, eksik değerler, ortalama, ortanca, aralık).
- Örüntünün bir grup etkisi olup olmadığını görmek için ikinci sütunu bir metin sütununun grupları arasında karşılaştırın.
- Nedensel bir açıklamayı sınamak, bu ürünün sunmadığı bir tasarım gerektirir (örneğin diğer etkenleri kontrol eden regresyon, zaman içindeki değişimler veya bir deney). Bu, burada mevcut olmayan gelecekteki bir araştırmadır.

#### compare · EN (deterministic, context: gdp_per_capita=output_per_capita, macro_region=geographic_region)

**gdp_per_capita across 5 groups of macro_region; highest Şahin, lowest Alpha**

Observations (computed by the Core):

- gdp_per_capita compared across 5 groups of macro_region, from 150 rows; 0 rows without a group value were left out.
- Alpha: n = 30 (0 missing); mean 14,713; median 15,476; sample standard deviation 4,814.7; range 4,559.3 to 24,065.
- Bravo: n = 30 (0 missing); mean 17,017; median 16,345; sample standard deviation 3,640.5; range 10,765 to 25,677.
- Charlie: n = 30 (0 missing); mean 19,867; median 19,495; sample standard deviation 4,522.8; range 7,902.4 to 32,756.
- Delta: n = 30 (0 missing); mean 22,878; median 22,608; sample standard deviation 3,898.2; range 14,791 to 31,430.
- Şahin: n = 30 (0 missing); mean 23,665; median 23,731; sample standard deviation 4,953.3; range 14,701 to 36,392.
- Highest group mean of gdp_per_capita: Şahin (23,665); lowest: Alpha (14,713); the difference is 8,951.7, the highest is 1.61 times the lowest. These are descriptive sample values, not tested differences.
- Every group has 30 valid values.

Hypotheses (not findings):

- Given your context (regions and an output or income column), differences between regions could reflect a different mix of industries and services (sector composition) rather than different productivity within the same sector. This is a hypothesis; the data here has no sector information.
- A third factor related to the columns involved could produce this pattern without a direct effect between them (confounding). Candidates are factors that differ across rows and are not part of this analysis.
- Differences between groups may reflect a different composition inside the groups (for example the mix of units or sizes) rather than a property of the groups as such.
- Given your context (an output-per-capita or income column), check whether its values are nominal or adjusted for prices and for living costs across places and periods. Differences in price levels can create or hide gaps.

Limitations:

- This text explains results the Core already computed; it does not verify them and it is not a statistical test. Explanations below are hypotheses to test, not findings.
- Everything refers to this sample of rows. No significance test, confidence interval, forecast or causal estimate was computed.
- Group summaries are descriptive. Differences between groups were not tested and do not carry over to a wider population.
- Groups with few values give unstable means; compare group sizes before reading differences.

Next analyses:

- Inspect the measured column on its own to see its overall spread and missing values.
- Relate the measured column to another numeric column to see whether another variable moves with it.
- Testing a causal explanation needs a design this product does not provide (for example regression that adjusts for other factors, changes over time, or an experiment). That is future research, not something available here.

#### compare · TR (deterministic, context: gdp_per_capita=output_per_capita, macro_region=geographic_region)

**gdp_per_capita, macro_region sütununun 5 grubunda; en yüksek Şahin, en düşük Alpha**

Observations (computed by the Core):

- gdp_per_capita, macro_region sütununun 5 grubu arasında 150 satırdan karşılaştırıldı; grup değeri olmayan 0 satır dışarıda bırakıldı.
- Alpha: n = 30 (0 eksik); ortalama 14.713; ortanca 15.476; örneklem standart sapması 4.814,7; aralık 4.559,3 - 24.065.
- Bravo: n = 30 (0 eksik); ortalama 17.017; ortanca 16.345; örneklem standart sapması 3.640,5; aralık 10.765 - 25.677.
- Charlie: n = 30 (0 eksik); ortalama 19.867; ortanca 19.495; örneklem standart sapması 4.522,8; aralık 7.902,4 - 32.756.
- Delta: n = 30 (0 eksik); ortalama 22.878; ortanca 22.608; örneklem standart sapması 3.898,2; aralık 14.791 - 31.430.
- Şahin: n = 30 (0 eksik); ortalama 23.665; ortanca 23.731; örneklem standart sapması 4.953,3; aralık 14.701 - 36.392.
- gdp_per_capita için en yüksek grup ortalaması: Şahin (23.665); en düşük: Alpha (14.713); fark 8.951,7, en yükseği en düşüğün 1,61 katıdır. Bunlar betimleyici örneklem değerleridir, sınanmış farklar değildir.
- Her grupta 30 geçerli değer var.

Hypotheses (not findings):

- Verdiğiniz bağlama göre (bölgeler ve bir üretim ya da gelir sütunu), bölgeler arasındaki farklar aynı sektör içindeki farklı verimlilikten çok farklı sanayi ve hizmet karışımını (sektör bileşimi) yansıtıyor olabilir. Bu bir hipotezdir; buradaki veride sektör bilgisi yoktur.
- İlgili sütunlarla ilişkili üçüncü bir etken, aralarında doğrudan bir etki olmadan bu örüntüyü doğurabilir (karıştırıcı etken). Adaylar, satırlar arasında farklılaşan ve bu analizde yer almayan etkenlerdir.
- Gruplar arasındaki farklar, grupların kendisinden çok grupların içindeki farklı bileşimi (örneğin birimlerin veya büyüklüklerin karışımı) yansıtıyor olabilir.
- Verdiğiniz bağlama göre (kişi başına üretim ya da gelir sütunu), değerlerin nominal mi yoksa fiyatlara ve yerler ile dönemler arası yaşam maliyetine göre düzeltilmiş mi olduğunu kontrol edin. Fiyat düzeyi farkları boşlukları yaratabilir ya da gizleyebilir.

Limitations:

- Bu metin Core'un zaten hesapladığı sonuçları açıklar; onları doğrulamaz ve bir istatistiksel test değildir. Aşağıdaki açıklamalar sınanacak hipotezlerdir, bulgu değildir.
- Her şey bu satır örneği için geçerlidir. Anlamlılık testi, güven aralığı, tahmin veya nedensel etki hesaplanmadı.
- Grup özetleri betimleyicidir. Gruplar arasındaki farklar sınanmadı ve daha geniş bir evrene genellenemez.
- Az değerli gruplar kararsız ortalamalar verir; farkları okumadan önce grup büyüklüklerine bakın.

Next analyses:

- Genel yayılımını ve eksik değerlerini görmek için ölçülen sütunu tek başına inceleyin.
- Başka bir değişkenin onunla birlikte hareket edip etmediğini görmek için ölçülen sütunu başka bir sayısal sütunla ilişkilendirin.
- Nedensel bir açıklamayı sınamak, bu ürünün sunmadığı bir tasarım gerektirir (örneğin diğer etkenleri kontrol eden regresyon, zaman içindeki değişimler veya bir deney). Bu, burada mevcut olmayan gelecekteki bir araştırmadır.


## Staged application (not installed)

Built from commit `f358674` (clean tree) into a folder outside `/Applications` (`~/axiom-studio-build/studio-004/`):
arm64, ad-hoc signed, 249 MB, archive `AXIOM-Studio-arm64.zip` (91 MB) SHA-256
`b0ca0cd44e132755cdce6167e97916fcc7e6404c31e01521beb2d2aa685268d8`. The build record carries the unchanged intro
hash. The installed canonical app was running during this work and was **not** touched. `install_app.py --plan`
reports: archive the installed app and the data folder (without the model pack), stage, swap, verify, register;
it needs `--quit-running` (a polite quit by path) because the app is running. The replacement happens only after
the owner's approval and review of this PR; rollback is `install_app.py --restore` with the archive the installer
writes. Commands: [INSTALL.md](../../studio/INSTALL.md).
