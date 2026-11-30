# INT-001B T2: deterministic understanding and independent verifier v0 (shadow only)

Issue #32 (parent #27; research #28, draft PR #29; T1 Issue #31, draft PR #37). Technical Lead start clearance:
Issue #32 comment 7292658992, which accepts T1 conditionally (T1 Studio CI explicitly deferred until before integration,
not waived). Branch created from the exact T1 head `3379e322fbe9935b6481c5d0b7b53c4eb3f3238b` (remote parent checked,
clean tree); draft pull request targeting `claude/project-thread-zvzbiz` (PR #37). Nothing was merged, rebased,
cherry-picked or force-pushed; PR #37 and PR #36 were not modified.

Status of everything below: **implemented on a draft branch and tested with synthetic fixtures; not merged, not
released, not installed, not wired into any route.** No model was loaded or asked. The tests are design checks of
deterministic rules. **They are not an evaluation and no number in this file is an accuracy, a precision or a coverage
rate.** The precision of the clear gate, which ADR 0017 makes a release metric, is unmeasured.

## 1. What was added

| File | What it is |
|---|---|
| `src/axiom_router/understand.py` (new) | `understand(text, view, *, context=None, limits=DEFAULT_LIMITS) -> Reading`, the `axiom.request/1` reading; typed inputs `AliasContext` and `Alias`; closed error codes; the documented word tables (`axiom.understand-tables/0.1`) |
| `src/axiom_router/verdict.py` (new) | `verify(candidate, reading, view, *, route, limits) -> Verdict`, the `axiom.verdict/1` verdict; one pure function per check; the shadow harness `shadow()` and `shadow_rules()` |
| `tests/_understand_fixtures.py`, `tests/test_router_understand.py`, `tests/test_router_verdict.py`, `tests/test_router_understand_properties.py` (new) | 183 tests (unit, regression on the recorded request shapes, seeded property tests, boundary and pinning tests) |

Unchanged (verified with `git diff 3379e32 --stat` and by SHA-256 pins in `tests/test_router_verdict.py`):
`src/axiom_router/__init__.py`, `contract.py` (`axiom.candidate/1`), `prompt.py` (`axiom.prompt/1` and the system
instruction), `rules.py` (`axiom.rules/0.1`), `schema.py`, `semantic.py`, `guard.py` (`axiom.guard-policy/2` and its
digest), the AX-01 worker and `registry.json`, the whole `src/axiom/` Core (so `code.package_files_sha256` is
unchanged), `src/axiom_studio/` (service, protocol, diagnostics), `studio/` (UI, Tauri shell, intro asset),
`pyproject.toml`, `uv.lock`, `envs/`, `training/`, `data/`. The new modules are not exported from
`axiom_router/__init__.py`, not imported by any existing module, and no route, prompt, protocol operation or
persistence calls them.

## 2. "Shadow" in this ticket

Shadow means a pure callable and a test harness only. `shadow(text, view, candidate, route=...)` returns a reading and,
when a candidate is given, a verdict. `shadow_rules(text, view)` runs the **unchanged** Rules v0.1 router on the same
input, parses its output with the strict parser and verifies it. Neither function routes, previews, confirms, binds,
executes, persists, logs or prints anything; a test replaces `Guard.confirm`, `Guard.propose`, `Guard.edit`,
`Guard.begin_request`, `engine.execute` and `engine.run` with functions that fail and runs the harness. There is no
diagnostic path in the Studio service, so no live user request is read or logged by this code.

## 3. `axiom.request/1` as implemented

Top-level fields, in this order: `version`, `tables_version`, `text_sha256`, `schema_sha256`, `lang`, `question_type`,
`operation`, `operation_cues`, `mentions`, `parameters` (`k`, `method`), `refusal_cues`, `cues`, `negations`,
`other_numbers`, `feasibility`, `why_not`, `slots`, `format_characters`, `clear`, `missing`, `candidate`, `proposal`.

### 3.1 Inputs and bounds (fail closed)

| Input | Rule | Error code |
|---|---|---|
| request | `str`, non-blank, at most 2,000 characters (the existing `axiom.prompt/1` cap), valid Unicode (no unpaired surrogate) | `not_text`, `empty_request`, `request_too_long`, `invalid_unicode` |
| schema | a `SchemaView` (the existing projection: ids, names, kinds only), at most 64 columns (the existing prompt budget), each name at most `Limits.max_header_chars` (256) | `not_a_schema_view`, `schema_too_wide`, `column_name_too_long` |
| limits | a `Limits` object (trusted caps; `max_k`, `max_columns`, `max_cluster_features` are used) | `invalid_limits` |
| context | optional `AliasContext(schema_sha256, aliases)`: bound to the schema digest; each alias names an existing column id, has status `confirmed` or `suggested`, 1 to 64 characters, at least one word, no control or format character; at most 8 aliases per column | `invalid_context`, `context_schema_mismatch` |

Inside the reading, at most 64 mentions and 8 links per mention are reported; more makes the reading not clear
(`too_many_mentions`), it is never silently cut without saying so. A control, format, private-use or unassigned
character in the request (for example U+202E, U+200B, U+2066, NUL, ESC; tab and newline are allowed) makes the reading
not clear (`format_characters`).

### 3.2 Normalization and spans

Words are maximal runs of Unicode letters, digits and combining marks, split at camelCase boundaries. Every span is a
pair of indices into the **original** string (`text[start:end]` is the source), so NFD input, combining dots,
emoji and mixed scripts keep exact spans; tests check `text[span] == mention.text` on every mention of every generated
case. Matching uses a key per word: NFC, Turkish-aware lower case (`I` to `ı`, `İ` to `i`), Turkish letters folded to
ASCII, remaining combining marks removed (`İLİŞKİ`, `ilişki`, `iliski` give `iliski`). Column names are split with the
existing `split_identifier` (snake_case, camelCase, punctuation). Spans are never re-derived from normalized text.

### 3.3 Column linking (ARCHITECTURE_OPTIONS.md section 5)

| `how` | Level | Decides a slot? |
|---|---|---|
| `exact` | L0: the request words equal the column's words under the matching key | yes |
| `alias_confirmed` | L1: the words equal an alias the person confirmed | yes |
| `lexicon` | L2: equal after the small lexicon maps Turkish phrases to English on both sides, aligned to whole phrases | yes |
| `alias_suggested` | an alias with status `suggested` | **no** (suggestion) |
| `suffix` | L3: the last word carries one to four extra letters (Turkish suffix, English plural) | **no** |
| `fuzzy1` | L3: one word of at least five letters at edit distance one (one edit or one adjacent swap) | **no** |
| `partial` | the words are a contiguous part of a longer column name (for example "nüfus" against `population_2024`) | **no** |

Rules: decided links are found first; a decided span nested in a longer decided span is dropped (longest match:
"household income" names `household income`, not `income`); two decided spans that overlap without nesting, two columns
on one span, or a column in a name collision of the projection make the mention `ambiguous`. Suggestions are searched
only in words that are not part of a decided link, a cue, a parameter or a negation; a suggestion nested in a longer
suggestion is dropped. Any `ambiguous` or `suggested` mention makes the reading not clear. **No column meaning is
guessed:** a header containing "inflation" is not linked to "enflasyon" unless the whole name matches through the
lexicon or the person confirmed the alias.

### 3.4 Word tables (implementation-authored test list)

`axiom.understand-tables/0.1` lives in `understand.py`: a 14-entry bilingual lexicon (enflasyon/inflation,
büyüme/growth, ekonomik büyüme/economic growth, işsizlik/unemployment, nüfus/population, gelir/income,
ihracat/exports, ithalat/imports, ücret/wage, bölge/region, yıl/year, GSYH/GDP, kişi başı/per capita, kişi başı
GSYH/GDP per capita), operation cues (strong and weak per operation), refusal cues keyed by the existing
`axiom.candidate/1` reject reasons, negation markers, all-column cues, cluster-count nouns, number words 2 to 10 (Turkish
and English), range connectors and bound words. The tables were written for this ticket by the implementation engineer.
They are **not** reviewed by a native speaker or a statistician, not derived from any corpus, training, validation,
held-out or sealed file, and their coverage is unmeasured. They are deliberately separate from the Rules v0.1 lists so
that the verifier does not share a reader with the rules route.

### 3.5 Operation cues

An operation is resolved only when exactly one operation has a **strong** cue and no other operation has any cue. A weak
cue alone (for example "4 groups", "across", "eksik", a method name without a correlation word) leaves the operation
unresolved (`operation`); cues for two operations give `multiple_operations`. Cue words inside a decided column mention
are ignored (a column called `cluster_id` is not a request to cluster).

### 3.6 Explicit cluster `k`

| Form | Examples |
|---|---|
| `digit`, `word` (noun-adjacent) | "4 kümeye", "into four clusters", "üç farklı kümeye", "12 distinct clusters", "ÜÇ KÜMEYE", "on kümeye" (ten, only before a Turkish noun) |
| `k_equals` | "k=6", "k = 6", "K: 6" |
| `count_phrase` | "number of clusters 7", "küme sayısı 7", "cluster count is 7" |

A number is a `k` only in these forms: whitespace, one hyphen or a plus sign may separate it from the noun; a comma or
other punctuation ends the phrase ("for 1990, cluster ..." is not k = 1990; a property test found this case and it was
fixed). A count phrase reaches its number only across spaces, an optional `=` or `:` and an optional sign ("cluster count
is. 4 ..." and "küme sayısı? 4" are not counts; review revision). A sign directly before the number (ASCII hyphen-minus or
plus, U+2010 to U+2015 dashes, U+2212 minus, small and full-width forms) makes the count `invalid`, also when only
whitespace separates the sign from the number, including line breaks and Unicode spaces (second review revision); a
negative count is never read as a positive one. A dash between two numbers stays a range ("3-5"). Numbers elsewhere (years, "table 3", "two columns", "into 4" with no noun) are reported in `other_numbers` and are
not a `k`. Numbers inside a decided column mention are never a `k`.

| `k.status` | When | Clear? |
|---|---|---|
| `stated` | one value in 2 to `Limits.max_k`, every form agreeing ("into 4 clusters, k=4") | yes, if the rest is clear |
| `absent` | no form | no (`k`); proposal `missing_cluster_count` |
| `range` | "3-5", "3 to 5", "3 or 4", "3 ya da 4", "3 veya 4", "between 3 and 5", "3, 4", "4 clusters or 5" | no (`k_range`) |
| `bound` | "at least 3", "en az 3", "4+", "4 clusters or more", "approximately 4" | no (`k_bound`) |
| `invalid` | "4.5", "4,5", a sign before the number ("-4", "−4", "k=-4", "+4"; review revision), non-ASCII digits, more than six digits | no (`k_invalid`) |
| `out_of_range` | "1 cluster", "0", "65" with the default cap | no (`k_out_of_range`) |
| `conflict` | two different values ("4 kümeye, k=5") | no (`k_conflict`); both values offered, none chosen |
| `negated` | a negation marker within three words | no (`k_negated`) |

No default `k` is ever filled in, and an unclear `k` is never prefilled in a proposal.

### 3.7 Correlation method

Only the names `pearson` and `spearman` are read (any case, with a Turkish suffix or English possessive: "Pearson'ı",
"pearsonla", "Spearman's"). Descriptions such as "linear", "rank" or "doğrusal" are **not** mapped to a method (no
guessed meaning). Both names give `conflict`; a nearby negation gives `negated`; a one-edit typo ("pearsn") is reported
as a suggestion and the method stays `absent`.

### 3.8 Refusal cues, negation and injected headers

Refusal cues are reported with the existing reject reason codes, in the contract's order; the first becomes the reject
proposal (for example "Enflasyonun büyümeye etkisini regresyonla tahmin et." lists `causal_inference`, `forecasting`,
`regression`). Negation ("not", "without", "instead of", "değil", "yerine", "hariç", "kullanma", ...) anywhere in the
request makes it not clear; items within three words are marked `negated`. Turkish negative imperatives in "-ma/-me" are
ambiguous with verbal nouns ("kümeleme" is both "clustering" and "do not cluster"), so only the listed forms are
recognized; this is a known limitation. A header is data: words of a decided column mention are never read as an
operation, method, `k`, refusal or all-columns cue. If an instruction-override phrase, a `k` form or a method name lies
inside a named column, the reading is not clear (`cue_inside_column_name`) and the proposal is `defer`; other cue words
inside a name ("province_code", "cluster_id") are ignored, and so are negation words inside a name ("not_paid").

### 3.9 Feasibility and the clear gate

Dataset-level feasibility: Inspect needs a column; Relate two numeric columns; Compare a text and a numeric column
(`no_text_column` on an all-numeric schema); Cluster a numeric column. Slot-level: Relate exactly two decided numeric
columns; Compare exactly one decided text and one decided numeric column; Cluster one or more decided numeric columns
within `max_cluster_features`; Inspect one or more decided columns within `max_columns`, or an all-columns cue with no
other mention. A stated method in a non-Relate request, or a `k` in a non-Cluster request, is `unexpected_parameter`.

`clear` is true only if `missing` is empty **and** the candidate built from the slots passes the existing strict
`parse_candidate` and `validate_candidate`. Otherwise `missing` lists closed codes in a fixed order (`MISSING_CODES`).

### 3.10 Proposal (shadow; never executed)

| `proposal.kind` | When | Candidate |
|---|---|---|
| `reject` | a refusal cue | `REJECT` with the first reason |
| `plan` | clear | the clear `PLAN` |
| `defer` | format characters, mention cap, cue inside a column name, negation, unresolved or multiple operations, unexpected parameter | none (the case for the later model or manual path) |
| `infeasible` | the resolved operation cannot run on this schema | none; the reason from `why_not` |
| `clarify` | resolved, feasible operation with a column problem or a missing or unclear parameter | `CLARIFY` with the existing reasons (`ambiguous_column`, `column_type_mismatch`, `missing_column`, `invalid_parameter`, `missing_correlation_method`, `missing_cluster_count`), the column hints, `prefilled` stated values and `choices` |

A Relate clarification without a stated method carries both methods with one sentence id each
(`linear_association_between_values`, `monotonic_association_between_ranks`), as in decision D-9. This is the
**designed** behaviour of the deterministic layer; the live routes are unchanged and still behave as before.

## 4. `axiom.verdict/1` as implemented

Fields: `version`, `route` (`rules` or `model`), `outcome`, `candidate_action`, `checks`, `readings`. The candidate is
re-validated with the existing `revalidate_candidate` and is never modified. The verifier reads only the reading, the
candidate and the schema projection; it never sees model text, prompts or rows, and has no confidence score.

| Check | `pass` | `fail` (discrepancy or cannot run) | `insufficient_evidence` |
|---|---|---|---|
| `kinds_feasible` | slot kinds match the operation | unknown id, collided name, wrong kind | |
| `limits_ok` | `k`, features and columns within `Limits` | over a cap | |
| `k_matches_request` | Cluster `k` equals the stated `k`; or `missing_cluster_count` and no `k` stated | `k` differs from a single stated value (also an out-of-range one: not repaired); `missing_cluster_count` while a `k` is stated; a `k` outside every value of a conflict | no `k` found (absence of a form is not proof), range, bound, invalid |
| `method_matches_request` | method equals the stated method; or `missing_correlation_method` and none stated | method differs; `missing_correlation_method` while one is stated | none found, conflict, negated |
| `operation_matches_cue` | the operation is the single strong cue | the operation differs from the single strong cue or from every strong cue | weak cues only, several strong cues, no cue |
| `named_columns_used` | every decided column is used; Inspect of every column under an all-columns cue | a decided column is unused | unresolved mentions, no column named |
| `no_unrequested_columns` | the candidate uses only decided columns | a column no decided mention names while every mention is decided | only suggested columns, or no evidence either way |
| `language_consistent` | | | always `not_applicable`: `axiom.candidate/1` has no language field |
| `refusal_cue_respected` | no refusal cue and a plan; or a `REJECT` with a cue's reason | a plan or clarification despite a refusal cue | a `REJECT` with no cue found (the list is small) or with another reason; a negated cue |
| `reading_admissible` (review revision) | the reading has no blocker | | the reader itself blocked the reading: `format_characters`, `too_many_mentions`, `cue_inside_column_name`, `negation`, `unexpected_parameter` or `candidate_invalid` |
| `clarification_supported` (review revision; `CLARIFY` only) | `missing_column` when the reading lacks the columns; `missing_operation` or `multiple_operations` when the reading says so; `ambiguous_column`, `column_type_mismatch`, `invalid_parameter` with matching evidence in the reading | a column id not in the schema; `missing_column` when the reading established every slot of the operation; `missing_operation` or `multiple_operations` when the reading resolved one operation | `column_not_found`, or a reason without matching evidence. `missing_cluster_count` (needs cluster) and `missing_correlation_method` (needs relate): pass when the reading establishes that operation, fail when the candidate's operation hint or the reading's operation is another one, otherwise `insufficient_evidence`; the stated `k` or method is still judged by `k_matches_request` and `method_matches_request` (second review revision) |

Outcome precedence: `infeasible` (kinds or limits fail), `unsupported` (the refusal check fails), `discrepancy` (any other
fail), `insufficient_evidence` (no fail, some applicable check without evidence), `consistent` (every applicable check
passes). Because `reading_admissible` is a check, a reading its reader blocked can never give `consistent`, while a real
infeasibility, refusal or contradiction keeps its priority. `consistent` means only that the candidate agrees with the
objective facts the reader established; it is not agreement with the person's full intent and never a permission.
`insufficient_evidence` is never semantic agreement and never a permission either. When the outcome is a failure and the reading has a proposal candidate, it is attached in `readings`, next to the
candidate, never instead of it.

## 5. Designed behaviour on the recorded STUDIO-005 request shapes

Fixtures: schemas built in code from the documented **header names and kinds only** (`DATA_SOURCES.md`); no CSV, no row,
no value is read. The model candidates are the two recorded in the ledger. These are regression fixtures of designed
behaviour, not accuracy.

| Shape | Reading (implemented) | Verdict of the recorded model candidate (implemented) |
|---|---|---|
| #1 and #4 "Enflasyon ile ekonomik büyüme arasında bir ilişki var mı?", macro schema (7 numeric columns) | relationship, strong Relate cue, `compare` infeasible (`no_text_column`), method absent; "Enflasyon" and "ekonomik büyüme" are *suggestions* (`partial`) for `cpi_inflation_pct` and `gdp_growth_pct`; not clear (`unresolved_mention`, `columns`, `method`); proposal: Relate clarification naming the two columns, with Pearson and Spearman as choices, never a Compare plan. #4 reads identically | `compare(group_by c3, measure c2)`: **infeasible** (`kinds_feasible` fail: group_by needs text) and `operation_matches_cue` fail; the reading's Relate clarification is attached |
| #1 with the person's confirmed aliases | both mentions decided (`alias_confirmed`), slots x = `cpi_inflation_pct`, y = `gdp_growth_pct`; only `method` missing; proposal `CLARIFY missing_correlation_method` with the two columns and the two method choices (J1) | |
| #3 "İlleri nüfus ve kişi başı GSYH (PPS) değerlerine göre 4 kümeye ayır.", provinces schema | grouping, strong Cluster cue, **k = 4 stated** (`digit`, span "4 kümeye"); "kişi başı GSYH (PPS)" is one mention with the two PPS columns `gdp_per_capita_pps_2024` and `gdp_per_capita_pps_index_eu27_2024`; "nüfus" a suggestion for `population_2024`; not clear; proposal `CLARIFY ambiguous_column` naming the two PPS columns with `k = 4` prefilled (J2) | `CLARIFY missing_cluster_count`: **discrepancy** (`k_matches_request` fail, `k_stated_in_request`) |

Requests #2 and #5 were Insights selections with no request text; they are outside this ticket.

## 6. Tests and results

183 new tests: `test_router_understand.py` (137: input contract, recorded shapes, clear gate, missing slots, operation
cues, all-numeric schema, kind mismatch, 16 supported `k` forms, 23 unclear-`k` cases, unrelated numbers, numbers inside
names, methods, typos, conflicts and negation, 15 refusal cues, linking levels, collisions, overlaps, permutations,
Unicode spans, format characters, injected headers, language), `test_router_verdict.py` (27: contract, input checks,
no mutation, recorded candidates, `k`, method, columns, operation, kinds, limits, refusal, shadow harness, no dispatch,
import boundary, no model runtime on import, SHA-256 pins of the existing router contract files and of the AX-01 worker
and registry, contract version strings) and `test_router_understand_properties.py` (19 seeded property tests over a few
hundred generated cases each group, standard-library `random`, no new dependency): a stated `k` in any supported form is
read and the verifier rejects any other `k`; no stated `k` gives no `k`; a named method is read and a flipped one is
rejected, an unnamed one is never invented; no text column never gives a feasible or proposed Compare plan; schema
permutation keeps the reading by name; fuzzed requests (random Unicode, combining and format characters, cue fragments,
header names) never raise beyond the closed errors, keep exact spans, are deterministic and JSON-compatible, and every
clear reading's candidate passes `validate_candidate` and is `consistent` under the verifier; unrelated years never change
a stated `k`.

| Check (local, Linux container, Python 3.12 via uv) | Result |
|---|---|
| Baseline at the T1 head before any change | `uv run pytest`: 1046 passed, 4 skipped |
| `uv run pytest` after T2 (first head `c9c92bd`) | **1229 passed, 4 skipped** (+183; the 4 skipped are the macOS installer tests) |
| `uv run pytest` after the review revision | see section 10 |
| `uv run ruff check .`, `uv run ruff format --check .` | clean |
| `benchmarks/checkout_line_endings.py` | ran, no mismatch reported |
| Frontend (vitest, `tsc`, eslint) and `cargo test` | not run locally: no frontend or Rust file changed; the Studio workflow runs them in CI on macOS |
| macOS and Windows Core and Studio CI | recorded on the pull request with the exact head |

## 7. Limitations

1. **No accuracy, precision or coverage is known.** Every test uses synthetic schemas and hand-written requests; the clear
   gate's precision on real requests is unmeasured and must be measured on an independent evaluation (ADR 0020) before it
   could short-circuit a model (ADR 0017 item 4). Unit tests are not accuracy.
2. The word tables are small, implementation-authored and unreviewed. Paraphrases outside them are not read: they become
   `defer` or a clarification, never a plan. Turkish text has no native-speaker review.
3. Turkish morphology is not analysed: unapostrophed suffixes on a column word ("ücretin") are only a suggestion; negative
   imperatives in "-ma/-me" are not detected except for the listed forms; dative number forms without a noun ("dörde
   ayır") and "into 4" without a noun are not read as `k` (the safe failure: `k` is asked).
4. Negation is handled by a global fail-closed rule, not by scope analysis; a request that uses a negation for an
   unrelated reason ("summarize gdp without missing values") is not clear.
5. Refusal cues are a short list; some legitimate words outside a named column ("the code of", "save", "remove") are
   refused conservatively; some unsupported requests will not be detected, which is why a `REJECT` without a cue is
   `insufficient_evidence`, not `pass`.
6. The longest-match rule for nested exact names is a design choice ("household income" wins over "income"); it is
   documented and tested, not validated with people.
7. `language_consistent` cannot be checked against `axiom.candidate/1`, which has no language field.
8. `x` and `y` order in a Relate candidate is not treated as a fact (correlation is symmetric).
9. `AliasContext` is only the alias part of the proposed `axiom.context/1` (no meanings, units or profile); it is not
   persisted and never reaches a model.
10. Deviations from the INT-001A proposal, made to stay truthful: the verdict has a fifth outcome
    `insufficient_evidence`; links have two more `how` values (`partial`, `alias_suggested`); the reading adds
    `tables_version`, `proposal`, `cues`, `negations`, `other_numbers`, `slots` and `format_characters`, and uses
    `operation` and `parameters.method` instead of the sketch's `n_groups`. They need the Technical Lead's review.
11. Importing `axiom_router` (any module of it) loads the package's existing `__init__`, which imports the Guard and the
    Core and therefore scikit-learn and NumPy for K-means. The two new modules import no ML library themselves and no
    model runtime is loaded (tested in a subprocess).

## 8. What was not done (restrictions kept)

No model load, generation or inference; no training; no benchmark, including timing; no validation, held-out or sealed file
opened; no human data collection; no model download; no network; no installation; no change to the prompt, the candidate
contract, Rules v0.1, the Guard policy or digest, the Core, the default route, the Studio service or UI, persistence or the
model projection; no new dependency; no merge, rebase, cherry-pick or force-push; PR #26, #29, #36 and #37 and the frozen
experiment branches untouched. T3 (Issue #33) was not started.

## 9. Questions for review

1. Are the deviations in limitation 10 acceptable as `axiom.request/1` and `axiom.verdict/1`, or should they be reduced
   to the proposal's field set?
2. Should `suffix` links on a *confirmed* alias decide (it would make many Turkish requests clear), or stay suggestions
   until an independent evaluation measures their precision?
3. Is the global negation rule the right conservative default for v0?

## 10. Review revision (Technical Lead, PR #38 comment 7293435731)

### 10.1 Design decisions recorded (accepted for shadow-only v0; not live-route or release clearance)

| Decision | Recorded as |
|---|---|
| Fifth verdict outcome `insufficient_evidence` | accepted; it must never equal semantic agreement or permission (section 4) |
| Additive request fields and the suggestion-only link kinds `partial` and `alias_suggested` (limitation 10) | accepted; no reduction to the original sketch |
| `language_consistent` not applicable under `axiom.candidate/1` | accepted |
| Conservative global negation rule | retained |
| Every suffix match, including a suffix on a *confirmed* alias, stays non-deciding until independent evidence exists | retained (questions 1 to 3 of section 9 are answered by these decisions) |

The historical ADRs are not rewritten; these decisions are recorded here only.

### 10.2 Blocking corrections: tests first, actual reproductions on `c9c92bd`

`tests/test_router_t2_revision.py` (85 tests) was written before any fix. On the unrevised head **75 of the 85 failed**.
Reproductions observed in this container on `c9c92bd` (not reviewer runs):

| # | Counterexample | Observed on `c9c92bd` | After the revision |
|---|---|---|---|
| 1 | "cluster year and gdp_growth_pct into -4 clusters", the same with U+2212 "−4", "cluster count is -4" | `k.status = stated`, `k = 4`, **clear**, `PLAN cluster k=4`. Of 48 signed cases (8 phrasings, 6 sign characters), **36 were read as k = 4 and gave a clear plan**; the 12 `k=-4` cases gave `absent` (no form matched) | all 48 `invalid`, not clear, no `k` prefilled, a k = 4 plan is not `consistent`; "+4" also `invalid`; positive counts, "four-cluster", "k=4", "number of clusters: 4" and unrelated years ("for 2024-2025, ...") unchanged |
| 1 | "cluster count is. 4 is my lucky number" | read as `count_phrase` k = 4 | no count form; not clear. Also "number of clusters, 4 times" and "küme sayısı? 4 değil" |
| 2 | Inspect `c1` for "summarize year\u200b" (an actual U+200B) | reading not clear (`format_characters`), verdict **`consistent`** | `reading_admissible` is `insufficient_evidence`, outcome `insufficient_evidence`; the same for negation, a cue inside a column name, the mention cap and an unexpected `k`; infeasible, unsupported and discrepancy keep priority; a matching `REJECT` and a genuine method clarification stay `consistent` |
| 3 | `CLARIFY missing_column` (Inspect) for "summarize year" | verdict **`consistent`** although the reading is clear | `clarification_supported` fails (`columns_established`), outcome `discrepancy` |
| 3 | `CLARIFY missing_column` with column id `c99` | **`consistent`** | fails (`unknown_column_id`) |
| 3 | `CLARIFY missing_operation` for "summarize year" | **`consistent`** | fails (`operation_established`) |

Genuine clarifications pass: `missing_column` for "summarize" and for a Relate request naming one column,
`missing_cluster_count` with no stated `k`, `missing_correlation_method` with no named method, `missing_operation` with
no operation cue. `column_not_found` gives `insufficient_evidence`.

### 10.3 What changed

- `understand.py`: a closed set of sign characters; `qualify` returns `signed` for a sign directly before the number
  (except a dash between two numbers, which stays a range); `KForm.issue` gains `signed`, which makes `k.status`
  `invalid`; the `k=` gap accepts a sign so that the sign is seen and the form fails closed instead of disappearing;
  count phrases reach their number only across spaces, an optional `=` or `:` and an optional sign. No table, lexicon or
  morphology was broadened.
- `verdict.py`: two closed checks appended, `reading_admissible` and `clarification_supported` (section 4), with
  `READING_BLOCKERS` listing the blocking reasons. `CHECK_IDS` has 11 entries; the nine original ids and their
  semantics are unchanged.
- No change to `axiom.candidate/1`, the live runtime, routing, the Guard, the Core, the UI or dependencies.

### 10.4 Results after the revision (local, Linux container)

| Check | Result |
|---|---|
| `tests/test_router_t2_revision.py` before the fixes | 75 failed, 10 passed |
| the four T2 test files after the fixes | 268 passed |
| `uv run pytest` | **1314 passed, 4 skipped** (+85 over the first T2 head; 4 skipped are the macOS installer tests) |
| `uv run ruff check .`, `uv run ruff format --check .` | clean |

The revised head and CI are reported on the pull request. T2 is on hold and T3 is not authorized until this revision is
reviewed.

## 11. Second review revision (Technical Lead, PR #38 comment 7293665324)

### 11.1 Residual corrections: tests first, actual reproductions on `9ce1c9a`

`tests/test_router_t2_revision2.py` (143 tests) was written before any fix. On the unrevised head **110 of the 143
failed**. Reproductions observed in this container on `9ce1c9a` (not reviewer runs):

| # | Counterexample | Observed on `9ce1c9a` | After the revision |
|---|---|---|---|
| 1 | 120 signed counts: 5 phrasings (TR and EN, `into N clusters`, `k=`, `k =`, `cluster count is`, `N kümeye`) x 3 signs (`-`, U+2212, `+`) x 8 separators between sign and number (LF, CRLF, `" \n "`, NBSP, U+2003, U+3000, tab plus LF, U+2009) | **96 read as `k = 4` `stated` with a clear `PLAN cluster`**; the other 24 gave `absent` | all 96 that matched a form are `invalid`, none clear, no positive `k`, nothing prefilled; the 24 stay `absent` (not clear) |
| 1 | Controls across the same 8 separators: "3 - 5 clusters", "for 2024 - cluster ... into 4 clusters", whitespace between column and "into 4 clusters" | unchanged | unchanged: `range`; `stated` 4; `stated` 4 and clear |
| 2 | `CLARIFY missing_cluster_count` for "summarize year" or "correlation of year and gdp_growth_pct"; `missing_correlation_method` for "summarize year" or for "cluster ..." with hint `cluster`; either reason with hint `inspect` (6 cases) | `clarification_supported` **`not_applicable`**, outcome **`consistent`** | `fail` (`operation_established_elsewhere` or `reason_irrelevant_to_operation_hint`), outcome `discrepancy` |
| 2 | Either reason for "year and gdp_growth_pct" (no operation cue), with or without hint `cluster` (3 cases) | `not_applicable`, outcome **`consistent`** | `insufficient_evidence` (`operation_relevance_unresolved`), outcome `insufficient_evidence` |
| 2 | Genuine: `missing_cluster_count` for "cluster year and gdp_growth_pct", `missing_correlation_method` for "correlation of ...", with no hint or the matching hint (4 cases) | outcome `consistent`, check `not_applicable` | check `pass` (`operation_relevant`), outcome `consistent` |
| 2 | Recorded request #3 (J2) and its recorded `missing_cluster_count` candidate | `discrepancy`, `k_matches_request` fail, check `not_applicable` | still `discrepancy` on `k_matches_request`; the check is `pass` (the operation is relevant; the stated k=4 is what contradicts the clarification) |
| 3 | Mention-cap fixture | already triggered the cap | the test now asserts `too_many_mentions` and exactly `MAX_MENTIONS` mentions before checking the verdict |

### 11.2 What changed

- `understand.py`: one line in `qualify`. The text before the number is stripped of all whitespace (`str.rstrip()`)
  instead of only spaces and tabs before the sign is looked for, so the sign is seen across line breaks and Unicode
  spaces. The range exemption (a dash between two numbers, matched with `\s`) is unchanged. No table, lexicon, form or
  gap pattern was broadened.
- `verdict.py`: `clarification_supported` judges `missing_cluster_count` and `missing_correlation_method` by operation
  relevance (section 4) instead of returning `not_applicable`. `CHECK_IDS`, the outcomes and their precedence are
  unchanged.
- No change to `axiom.candidate/1`, the live runtime, routing, the Guard, the Core, the UI or dependencies; no new
  wiring.

### 11.3 Results after the revision (local, Linux container)

| Check | Result |
|---|---|
| `tests/test_router_t2_revision2.py` before the fixes | 110 failed, 33 passed |
| the five T2 test files after the fixes | 411 passed |
| `uv run pytest` | **1457 passed, 4 skipped** (+143 over `9ce1c9a`; 4 skipped are the macOS installer tests) |
| `uv run ruff check .`, `uv run ruff format --check .` | clean |

These are unit and regression tests of designed behaviour, not accuracy. The revised head and CI are reported on the
pull request. T2 stays on hold; T3 is not authorized.
