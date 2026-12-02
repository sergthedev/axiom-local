# INT-001B T1: diagnostic provenance and architecture governance

> The T2 report (Issue #32, deterministic understanding and verifier v0, shadow only) is in
> [T2_UNDERSTANDING.md](T2_UNDERSTANDING.md). The T3 report (Issue #33, schema-conditioned output constraint, offline
> automaton and mock token mask) is in [T3_CONSTRAINT.md](T3_CONSTRAINT.md). This file is the T1 report and is otherwise
> unchanged.

Issue #31 (parent roadmap #27; research #28, draft PR #29). Technical Lead start clearance: Issue #31 comment 7289226944.
Branch: stacked on the exact PR #29 documentation head `15d31fcb2be4843eacaabf177208c2fccbe3e7e4` (reviewed, CI green),
pull request targeting that PR's branch, **draft**. Independent of T0 (draft PR #36, the Guard preview fix on the PR #26
branch): nothing from it was merged, cherry-picked or rebased.

Status of everything below: **implemented on a draft branch, tested with the FAKE worker and synthetic fixtures; not
merged, not released, not installed.** No model was loaded or asked. This is not a model evaluation and says nothing about
the accuracy of the installed adapter, which remains unmeasured.

The report keeps the two kinds of change apart, as requested.

## Part A. Governance changes (documentation only)

| Change | Where |
|---|---|
| ADR 0017, 0018 accepted as bounded design decisions (not runtime authorization); ADR 0019 accepted with the approved dependency policy; ADR 0020 accepted for protocol preparation only. Each ADR carries an *Acceptance record* stating what is and is not authorized; original text unchanged | `docs/decisions/0017` to `0020`, `docs/decisions/README.md` |
| ADR identifier reservation: 0013 and 0014 stay Studio, 0015 to 0020 stay, **0021** reserved for original EXP-TR03 ADR 0013, **0022** for original EXP-TR04 ADR 0014, with a provenance map (frozen refs, Git blobs, SHA-256 of the original files) and a verification across every branch and pull-request head. Nothing renamed or rewritten | [docs/decisions/ID_RESERVATIONS.md](../../decisions/ID_RESERVATIONS.md) |
| Scope lock: static local versioned method-card lookup allowed as a design; the correlation matrix explicitly authorized under review; RAG, advanced retrieval, forecasting still excluded; no other roadmap item can widen it | `AGENTS.md` |
| Contributor workflow: the approved stacked-draft-branch exception to the main-first workflow (named parent, draft only, nothing merged, rebased, cherry-picked or force-pushed) | `AGENTS.md`, `CONTRIBUTING.md` |
| Dependency policy recorded (`scipy` direct pin at the locked 1.18.1 belongs to T4; `statsmodels` and high-precision oracles dev-only; no `pandas`); the T4 text that said "transitive" is reconciled in favour of the direct pin with an *Amended* note | ADR 0019, `docs/research/intelligence-001/TICKETS_AND_DEPENDENCIES.md` |
| Proposed, accepted and shipped stated side by side, with the decision log and the gates that stay closed | [GOVERNANCE_STATUS.md](GOVERNANCE_STATUS.md) |
| Design policy for relationship questions without a named method (concise Pearson versus Spearman clarification) and the recommendation to keep the deterministic Insights order until a blind expert comparison; both recorded as design, **no live route changed** | ADR 0017 acceptance record |
| Ledger template for future authorized runs; the STUDIO-005 ledger is unchanged | [MODEL_REQUEST_LEDGER_TEMPLATE.md](MODEL_REQUEST_LEDGER_TEMPLATE.md) |

Two accuracy corrections found while recording (also listed in GOVERNANCE_STATUS): the Core's recorded identity field is
`code.package_files_sha256`, not `engine_sha256` as the INT-001A prose said; and the T4 "transitive" versus "direct"
wording. No claim is made that all earlier ADRs are ratified; ADRs 0002 to 0006 and 0009 to 0016 are still Proposed.

Guarded by `tests/test_governance_records.py` (5 tests: ADR status lines against the index and acceptance records, earlier
ADRs still Proposed, reserved identifiers unused and original hashes present, scope-lock exclusions intact, no dependency
edit made early).

## Part B. Diagnostic provenance (code)

### What was added

- `src/axiom_studio/diagnostics.py` (new): builds the record `axiom.diagnostic/1`
  `{version, kind, id, outcome, code, route, route_version, pack, message{en,tr}}`.
  - `outcome` and `code` come from **closed allow-lists** that are derived from the codes the existing contracts actually
    raise (planner: `CandidateError`, `SemanticError`, `PlanError` at binding, `WorkerError`, `PackError`, the Guard's
    request states, the contract's clarify and reject reasons; Insights: the `CandidateRejected` family `invalid_json`,
    `invalid_shape`, `unknown_id`, `duplicate_id`, `invalid_list`, and the fallback reasons). Anything else becomes
    `unspecified`; an unknown outcome gets a generic message. Drift tests compare each allow-list with the source.
  - `route` is `manual`, `rules` or `model` and is set only where the code actually handed the request to that route;
    `null` when none was used (for example an Insights request refused before the model was asked). `pack` is the registry
    pack id and version, only for the model route and only if both are known; no adapter hash, revision, path or file name.
    `route_version` is the Rules version for the `rules` route.
  - `message` is one bilingual (English and Turkish) sentence per outcome, with a few sub-code specific sentences. No
    interpolation: nothing from a request, a model or a dataset can enter it.
  - `DiagnosticCounts`: bounded in-memory counters of closed identifiers (integers only; 512-key bound plus an overflow
    counter), never persisted or sent.
- `src/axiom_studio/service.py`: planner replies (`ax01_propose`, `propose_rules`, `propose_plan`, `edit_plan`) gain an
  additive `diagnostic` field; the cancelled model reply too. `src/axiom_studio/insights_service.py`: `insight_generate`
  replies gain a top-level `diagnostic` (never inside the insight document, so its identity hashes are unchanged).
- Studio interface (`studio/src`): the review card shows the route and the diagnostic identifier, and uses the diagnostic's
  translated sentence when no translated text exists for a code; the Insights outcome line says the specific reason, with
  the identifier. An older service reply without `diagnostic` renders as before.
- Left unchanged (verified by `git diff` against the PR #29 head): `src/axiom/`, `src/axiom_router/`,
  `src/axiom_studio/ax01/` (worker, prompt, decoding, registry), `src/axiom_studio/insights/`, the Tauri shell, `uv.lock`,
  `envs/`, `training/`, `data/`. `pyproject.toml` changed only by two per-file lint exemptions for long bilingual lines.
  The intro asset `studio/src/intro/assets/intro-2880x1440-60fps.mp4` is byte-identical
  (SHA-256 `3396a837640a223e2fd24eec88763aeb22aaaafa391ffbb8cb389742b8c29cf1`).

### Tests (FAKE worker and synthetic fixtures only; contract tests, not evaluation)

`tests/test_studio_diagnostics.py` (80 tests, 46 in the first head and 34 added in the review revision below):

- allow-list and message coverage, and drift guards against the source of every raising module;
- planner: each of `invalid_json` (three codes), `invalid_candidate`, `semantic_invalid` (unknown column, wrong column
  kind, k out of range), `clarify`, `reject`, `awaiting_confirmation`, `binding_rejected` (workload cap), `router_timeout`,
  `router_error` (crash, oversize), `router_unavailable`, `cancelled`, `stale_response`; rules and manual routes; the
  legacy reply fields unchanged, results and hashes unchanged;
- Insights: `invalid_json`, `invalid_shape` (two ways), `unknown_id`, `duplicate_id`, `invalid_list` (two ways), `ok`,
  `timeout`, `model_error`, `model_unavailable`, `model_busy` (two ways), `cancelled`; the interpretation document is
  identical to the deterministic one on every fallback;
- privacy: a marker in the request and in the model output, the dataset path and file name, column names, hashes, tokens
  and ids never appear in any diagnostic or count; nothing is written to the data folder, printed or logged;
- counts: bounded, thread safe, memory only, no new protocol operation.

`studio/src/test` (5 new frontend tests): diagnostic shown with route and identifier; sentence used when no translation
exists; older replies unchanged; Insights specific reason; Insights unchanged without a diagnostic.

### Results (local, Linux container, Python 3.12.3 via uv, Node 22)

| Check | Result |
|---|---|
| Baseline on the PR #29 head before any change | `pytest`: 961 passed, 4 skipped; vitest 144 passed |
| `uv run pytest` after T1 (revised) | **1046 passed, 4 skipped** (4 skipped are the macOS installer tests); +85 tests: 80 diagnostics, 5 governance (the first head had 1012) |
| `uv run ruff check .` and `ruff format --check .` | clean |
| `npm test` (vitest) | **149 passed** (+5) |
| `npx tsc --noEmit`, `npx eslint .` | clean |
| `cargo` (Tauri shell) | **not run locally**: no Rust file changed; the shell's tests run in CI on macOS |
| macOS and Windows Core and Studio CI | recorded on the pull request after the push (see the PR report for the exact head and run links) |

### Limitations

1. The diagnostics were exercised only with the FAKE worker. No real model, adapter or pack was loaded; the behaviour of the
   real worker on real outputs is therefore *not* observed. The sub-codes come from the code paths, and the allow-lists
   are checked against the source, not against any live run.
2. A `PackError` or `WorkerError` code that a future change introduces becomes `unspecified` until the allow-list is
   extended; the drift tests fail for the modules that were scanned, but not for new modules.
3. `route` means "handed to that route". It does not say that the route's answer was right, and a manual or rules route
   still shows the confirmation preview and the Guard exactly as before.
4. The counts are not exposed by any protocol operation and nothing exports them: a sanitized, user-controlled export
   needs a new operation (and a matching change in the Rust allow-list and the TypeScript operation list, which a test
   keeps in step) or an extension of `export_artifact`, whose contract today covers only a result or a Passport.
   **Export is deferred**; no existing contract supports it.
5. Turkish messages are written by the implementation and have not had a native-speaker review.
6. The interface change was verified by component tests only; the staged native app was not rebuilt or driven, and the
   installed app is untouched.
7. This does not change the prompt, validation, decoding, model, Guard or execution semantics, the result or Passport
   format, or the legacy compatibility surface. It adds a field; consumers that ignore unknown fields are unaffected.
8. The relationship-question policy and the Insights recommendation are documented only; live behaviour is as before,
   so request #1 of STUDIO-005 would still be answered as it was.

### What was not done (restrictions kept)

No model load, generation or inference; no training; no benchmark, including timing; no validation, held-out or sealed
file opened; no human data collection; no model download; no network in the runtime; no installation; no merge, rebase,
force-push or cherry-pick; no change to any frozen experiment branch (PR #11, #13, #15, #16), to PR #26, #29 or #36, to
user data, or to the installed application. T2, T3, T4 and T6 (Issues #32 to #35, approved in principle, blocked at their start gates) were not started.

## Review revision (Technical Lead, PR #37 comment 7289918997; head `c64f44d` revised)

Four narrow corrections, tests written first. No provider, Guard, model or runtime behaviour changed; fallback status,
route and the original reply fields are as before.

| # | Correction | Before (tests first, on `c64f44d`) | After |
|---|---|---|---|
| 1 | `model_unavailable` wording: the outcome sentence no longer says "not loaded"; each known sub-code has its own static EN/TR sentence (`unsupported`, `not_installed`, `installed`, `installing`, `verifying`, `loading`, `unloading`, `error`, `insight_unsupported`, `invalid_purpose`); `model_busy` wording made neutral with specific sentences for `busy` and `insight_in_progress`. No sentence claims inference or an executed analysis; "selected and ordered" appears only for `ok` | a loaded pack without the Insights contract was reported as "AX-01 is not loaded" | specific sentence ("has no Insights capability, so it was not asked"); route and pack as before; the worker is not asked (`requests_made == 0`) |
| 2 | `_PROVIDER_STATES` reconciled with `provider.STATES`: `installing`, `verifying`, `unloading` were missing and became `unspecified`; `model_unavailable` now allows every state in which the model cannot be asked (all but `ready` and `busy`) plus `insight_unsupported` and `invalid_purpose`; unknown values still become `unspecified`; a drift test compares the vocabulary with the provider | the three states reported as `unspecified` | reported by name; drift test added |
| 3 | `re.match` replaced by `fullmatch` for pack id, pack version and the rules version (the patterns lost their anchors). The old patterns accepted a trailing newline (`"ax01-test-pack\n"` and `"axiom.rules/0.1\n"` passed) | those two inputs passed the check | rejected; tests for trailing newline and spaces, tabs, `/` and `\\` separators, a leading `-`, empty, 65 characters, non-ASCII letters and digits, a NUL; every id and version in `registry.json`, the test pack and the current `RULES_VERSION` still pass |
| 4 | `TICKETS_AND_DEPENDENCIES.md`: the historical status ("no ticket is open") kept as the record of the proposal and separated from a current-status table: T2 #32, T3 #33, T4 #34, T6 #35 are open, approved in principle and blocked at their start gates; T5 and T7 not separately authorized; dependency order unchanged. `GOVERNANCE_STATUS.md` and the development log say the same | text said T2 to T7 were not open | corrected; a test keeps the text and the status table in step |

Before the fixes, 9 of the 34 new tests failed (3 provider states, the loaded-pack case, the wording test, the pack
and rules newline cases, the provider vocabulary drift test, the ticket text); after, all 80 pass. Local checks on the
revised tree: `uv run pytest` **1046 passed, 4 skipped**; `ruff check` and `ruff format --check` clean; vitest **149
passed**; `tsc` and `eslint` clean. The frontend was not changed in the revision (it renders the service's sentence).
The exact head and the macOS and Windows Core and Studio CI results are reported on the pull request.
