# Development log

Chronological, factual record. Failures and tradeoffs are included. Paths are sanitized.

## 2026-11-25 — Issue #1: bootstrap

### Starting state
- The remote repository had a single branch, `idk`, with one seed commit (`.gitignore`, `LICENSE`, `README.md`).
  There was no `main`. `main` was created from that seed commit and the foundation commit added on top
  (no force push; `idk` was left untouched).
- The seed `LICENSE` named a former GitHub username as copyright holder. The owner confirmed the current
  handle (`sergthedev`, same account) and asked for it to be updated; done in the foundation commit.

### Environment findings (failures/blockers encountered)
- The Mac initially had only system Python 3.9.6 (below the required 3.11/3.12), no `uv`, and no GitHub CLI.
  With the owner's explicit approval, `brew install python@3.12 uv gh` was run (Homebrew).
- Installed versions: Python 3.12.16, uv 0.13.10, GitHub CLI 2.105.0.

### Governance addendum and tradeoffs (approved 2026-11-25)
- Evidence-first files (REFERENCES, CLAIMS, ADRs, research register, experiment template) were created before any
  engine code. Tradeoff: more up-front documentation for a placeholder package; accepted to fix the habits early.
- Only two repository skills were added (`axiom-source`, `axiom-pr`); no third-party skills, agents or MCP servers.
  The skill format was checked against the official documentation (REF-001); part of that page was read through a
  summarized fetch rather than verbatim.
- Model/effort identifiers are not recorded in repository files by the implementing tool's policy; see
  `AI_CONTRIBUTIONS.md`.
- Runtime has zero third-party dependencies; dev tools pinned exactly in `pyproject.toml` and locked in `uv.lock`
  (tool and package versions chosen from PyPI metadata, REF-004).

### Local verification run (measured, single run)
- Hardware/OS: Apple Silicon (`arm64`), macOS 27.0.1.
- Python 3.12.16 (Homebrew), uv 0.13.10. Fresh virtual environment (previous `.venv` removed).

| Command | Exit status | Result |
|---------|-------------|--------|
| `uv sync --locked --python 3.12` | 0 | 7 packages installed (axiom-local, iniconfig 2.3.1, packaging 26.4, pluggy 1.7.0, pygments 2.21.0, pytest 9.2.0, ruff 0.17.6) |
| `uv run pytest` | 0 | 1 passed |
| `uv run ruff check .` | 0 | All checks passed |
| `uv run ruff format --check .` | 0 | Files already formatted |

Limitations: one machine, one run, not independently verified; Windows and CI results are reported on the issue
after the workflow actually runs, not asserted here. The single smoke test proves only that the package imports.

## 2026-11-25 — Issue #2: deterministic statistical core

### Scope and starting state
- Authorized by the owner and the technical lead ([decision](https://github.com/sergthedev/axiom-local/issues/2#issuecomment-7167523230),
  updated Issue #3 requirements read for compatibility only; nothing from Issue #3 was implemented).
- Starting point: `main` at `1d3b646`; branch `feat/issue-2-deterministic-core`; one pull request, sequential focused commits.
- Not implemented on purpose: UI, language model, training, replay/run passport (Issue #3), correlation matrix and outlier
  flags (deferred P1), p-values, confidence intervals.

### Issue #1 review follow-ups applied
- `C-003`, this log and ADR 0001 now cite CI run 45644347806 for commit `1d3b646`. That run was inspected independently
  by the technical lead (reviewer-observed); the earlier local run on the Mac remains implementer-reported.
- The technical lead's review is recorded in `AI_CONTRIBUTIONS.md` as an AI review, not a human check; the Issue #1
  configuration report is linked there instead of writing a model identifier.
- Python 3.11 support was an untested claim; it is removed (the stack requires Python 3.12, ADR 0002).
- GitHub Actions are pinned to commit SHAs (`actions/checkout` and `actions/setup-python`, both tag v7, resolved with the
  GitHub API); `uv` is pinned by version in the workflow. Build-tool pinning beyond that remains future hardening.
- Branch protection could not be read through the integration (HTTP 403 in the lead's review). It was not checked or
  changed here; the owner should verify it in repository settings.

### Environment
- Apple M5 (arm64), 16 GiB, macOS 27.0.1, CPython 3.12.16 (Homebrew), uv 0.13.10.
- Locked runtime stack: numpy 2.5.5, pydantic 2.14.4, scikit-learn 1.9.1, threadpoolctl 3.8.0 (transitive scipy 1.18.1, joblib 1.6.0
  and others in `uv.lock`). cp312 wheels for macOS arm64 and Windows amd64 exist per PyPI metadata (REF-019).
- NIST data and certified-value pages were downloaded with `curl` and cross-checked; license basis in `THIRD_PARTY_NOTICES.md`.

### Implementation order and commits
1. Dependencies, input guard, canonical JSON, typed plans and binding (ADRs 0002, 0003, 0005).
2. Inspect with NIST and exact-oracle validation (ADR 0004).
3. Relate, then Compare, then Cluster (ADRs 0004 and 0006), each with its own tests.
4. Engine-level tests and a fully synthetic economics example; evidence scripts; documentation.

### Failures, findings and deviations (recorded, not hidden)
- **Quartile accuracy criterion failed once.** First criterion: quartile within 2 ulp of the result. On 300 seeded random datasets the
  worst error was 4.0 ulp. Analysis of the worst case showed cancellation in `a + t*(b-a)` (0.125 ulp at the operand scale; all
  600 quartiles within 0.5 operand-scale ulp). The criterion was replaced by an operand-scaled one. This revision was made after seeing
  the failure; it is derived from the formula, not tuned to a passing value, but it is post hoc and is flagged as such in ADR 0004 and EXP-001.
- **Standard-library `statistics.correlation` is wrong at extreme scales** (3.12.16): `0.0` for data near 1e200, a false "constant"
  error near 1e-200. A range guard (exact power-of-two scaling) was added; SciPy was not added as a direct dependency (ADR 0004).
- **Default multi-threaded K-means was not bit-reproducible** in a 20-fit experiment (7 distinct outputs in the first run, 9 in the final run); single-threaded fits gave 1 both times.
  The engine fits single-threaded (ADR 0006). One machine only.
- **The near-constant Pearson rule is conservative** against algorithmic error (EXP-001, section 5); kept because it is justified by input
  representation uncertainty, and documented as a limitation.
- **Test-authoring mistakes caught by the tests:** a hand-calculated group variance in a Compare test was first written as 13 instead of
  7 ((4+1+9)/2); the test, not the engine, was wrong. A malformed schema in a record-width test was also caught.
- `ruff format` rewrote the README code example (the installed ruff formats Markdown code blocks).
- The first evidence run was made at commit `eb111b7` with an unrelated dirty tree; the evidence scripts were re-run on a clean tree at the
  final code commit and those results are the ones recorded.

### Local verification run (measured, one run)
| Command | Exit status | Result |
|---------|-------------|--------|
| `uv sync --locked` | 0 | environment from `uv.lock` |
| `uv run pytest -q` | 0 | 206 passed (about 17-19 s) |
| `uv run ruff check .` | 0 | All checks passed |
| `uv run ruff format --check .` | 0 | formatted |
| `uv run python benchmarks/issue2_candidate_smoke.py` | 0 | EXP-001 section 4 |
| `uv run python benchmarks/issue2_evidence.py` | 0 | EXP-001 sections 1-3, 5-8 |

Limitations: one machine; the author of the engine also wrote the tests and oracles; no independent reviewer has reproduced
these results; Windows numerics are not measured (see `EXP-001`).

### CI for the pull request
- GitHub Actions run [45656746267](https://github.com/sergthedev/axiom-local/actions/runs/45656746267) on PR commit `1a8c63d`: `test (macos-latest)` passed (14 s) and `test (windows-latest)` passed (43 s). Observed by the implementer; the workflow runs `uv sync --locked`, ruff check/format check and pytest only. This is not a numerical comparison between platforms.

## 2026-11-25 — Issue #2, PR #6: technical review response (four merge blockers)

Review: [technical lead review of head `1a8c63d`](https://github.com/sergthedev/axiom-local/pull/6#issuecomment-7168446160) (an AI-assisted static review; not independent human
sign-off). Addressed on the same branch with focused commits; no history was rewritten, nothing was merged, Issue #3 was not started.

### CI observation record (reviewer-observed, distinct from local runs)
- The technical lead verified run [45656746267](https://github.com/sergthedev/axiom-local/actions/runs/45656746267) directly: both jobs succeeded, 206 tests passed on
  Windows x64 (CPython 3.12.10, 9.44 s) and on macOS arm64 (CPython 3.12.10, 6.36 s); checkout merge SHA `61f14f6588d9ce4705fa20817ec2bf76c7378d4b`; the head
  commit was `1a8c63d24aa8681d7512241a4e949392596b3a81` and the diff from the final code commit `f92117a` was documentation/evidence only.
- The implementer's local runs (Apple M5, macOS 27.0.1, CPython 3.12.16, locked environment) are separate and implementer-reported. CI and local runs used different
  CPython patch versions. Neither establishes numerical agreement between platforms (not claimed).

### Blocker 1: quartile and IQR extreme-range correctness
- Finding: the first quartile implementation (NumPy `linear`) reported IQR overflow for `[-M, M]`; the exact answer is representable (q1 = -M/2, q3 = M/2, IQR = M). The test I
  had written asserted the overflow, so it encoded the defect. The test was replaced, not the evidence: EXP-001 and its recorded quartile failure are untouched.
- Fix: median and type-7 quartiles are exact rationals rounded once; true overflow (exact value beyond binary64) and exact-nonzero underflow are distinguished and reported as null
  with a reason for every statistic (ADR 0004, amendment 1). New regressions: `[-M, M]` known answers, `[-M, -M, M, M]` true IQR overflow, cancellation case, subnormal cases,
  mean/median/quantile underflow policy, NumPy as cross-check only.

### Blocker 2: confirmation set for the post-hoc quartile revision
- EXP-002 was pre-registered (criteria, seeds, families, denominators, oracle formulation, derived NumPy bound) and committed before any data were generated, then run on a clean tree.
- Results: production 0 value and 0 classification mismatches in 8,000 evaluations. NumPy: the EXP-001 revised criterion was **falsified** on held-back data (1.125 operand-scale ulp), the
  newly *derived* first-order bound (4 operand-scale ulp) held, the original result-ulp criterion failed again (up to 1,048,576 ulp under cancellation), and 69 representable results were non-finite.
  The EXP-001 "<= 1 operand ulp" bound was not derived tightly; this is recorded rather than adjusted.

### Blocker 3: validated-plan boundary and resource guards
- Revalidation from field values at `bind_plan` and `execute`; limits supplied at execution are re-checked; bounded plan JSON (bytes, nesting, value count) with structured errors for
  pathological input; BoundPlan documented as data, not a signature; result bytes fixed at construction (`core` is a copy). Tests in `tests/test_plan_boundary.py` (ADR 0005, amendment 1).

### Blocker 4: K-means resource and verification contract
- v1 solver ranges and a joint workload cap checked before any fit; solver output validation; warnings and FloatingPoint exceptions guarded across scaler, fit and checks; exact power-of-two
  feature scaling so tiny/huge magnitudes are valid; `centroid_fixed_point` renamed `centroid_consistency_approx` with a separate Lloyd label fixed-point diagnostic; EXP-003 measured throughput for the cap
  (ADR 0006, amendment 1). The in-process repeat test was renamed `test_twenty_in_process_repeats_are_byte_identical` (subprocess replay evidence is EXP-001 section 8 and `test_fresh_processes_...`).
- Behavior change to note: a feature with magnitude above 2^500 was previously rejected (`unsafe_scale`); it is now valid because of the exact scaling.

### Other review items
- `REFERENCES.md` REF-009 and ADR/notice text updated so they no longer say production quartiles use NumPy; NIST attribution and EXP-001 are unchanged.
- ADRs 0002-0006 remain Proposed until the owner decides.
- Branch protection: the review observed `protected=false` and no rulesets. Not changed from this branch; the owner must verify/enable suitable protection and status checks before merge.
- The PR header contains the automated project-thread attribution link required by this workflow; whether to keep the public link is the owner's decision. No history was rewritten.

### Local verification after the fixes (measured, one run; Apple M5, macOS 27.0.1, CPython 3.12.16, locked environment)
| Command | Exit status | Result |
|---------|-------------|--------|
| `uv sync --locked` | 0 | environment from `uv.lock` |
| `uv run pytest -q` | 0 | 259 passed (about 17 s), including the NIST and example tests on the new code |
| `uv run ruff check .` | 0 | All checks passed |
| `uv run ruff format --check .` | 0 | 75 files already formatted |
| `uv run python benchmarks/issue2_quartile_confirmation.py` | 0 | EXP-002 |
| `uv run python benchmarks/issue2_cluster_workload.py` | 0 | EXP-003 |

EXP-001 describes the code at commit `f92117a` (before these fixes) and is deliberately not re-run or edited; the NIST comparisons are re-asserted by `tests/test_nist.py` on the current code.
The pull request CI for the fixed head follows.

### CI for the fixed head (implementer-observed)
- GitHub Actions run [45661119280](https://github.com/sergthedev/axiom-local/actions/runs/45661119280) on head `972d733`: `test (macos-latest)` passed (259 tests in 12.11 s, CPython 3.12.10, darwin) and
  `test (windows-latest)` passed (259 tests in 9.43 s, CPython 3.12.10, win32). Locked install, lint, format check and pytest only; observed by the implementer from the run logs, not yet re-verified by the reviewer.
  The head after this entry is a documentation-only commit with its own CI run.

## 2026-11-25 — Issue #2, PR #6: final technical re-review (original-unit numeric range)

Review: [technical re-review of head `cc70cfa`](https://github.com/sergthedev/axiom-local/pull/6#issuecomment-7169191502) (AI-assisted static re-review; blockers 1-3 accepted, one narrow issue left in blocker 4).

- **Reproduced end to end** (before any change): `x = [0, 5e-324, 0, 5e-324]`, k = 2 returned `scaler.scale = [0.0]` for a varying feature. Neighbouring probe `x = [0, 5e-324, 1e-323, 0, 5e-324, 1e-323]` showed a second defect of the same kind: a cluster mean reported as `0.0` for the exact value 2.5e-324 (a false zero). Max-range and mixed-sign subnormal inputs with representable results were fine.
- **Cause:** the inverse power-of-two conversion of the scaler and the original-unit cluster means ran outside the guarded block and without an exactness check; pre-scaling could also flush tiny entries (the previous test even allowed k=2 on such data).
- **Fix (conservative rejection, no schema change; ADR 0006 amendment 2):** exact round-trip required for original-unit scaler statistics and, via the shared Inspect mean rule, for cluster means (`original_units_not_representable`); lossless pre-scaling required (`prescaling_underflow`). The earlier permissive collapse policy is revised and documented.
- **Regression tests:** the reported counterexample, a scaler that would round in original units, a cluster mean that underflows (found by exhaustive search of small subnormal fixtures), lossy pre-scaling (named features), valid cases (mixed-sign subnormals, max range, wide lossless ranges) and a non-finite conversion. Five of the new tests were confirmed to fail on the previous source.
- **Wording corrected:** W (rows x k x features x n_init x max_iter) is a conservative iteration-work proxy, not a measured count of distance evaluations and not a wall-time guarantee; the "30-35 s" statement in ADR 0006 and the EXP-003 manifest was withdrawn (the EXP-003 table and `results.json` are unchanged; the correction is marked in the manifest).
- Preserved: EXP-001, EXP-002 and the EXP-003 data. No Issue #3 work, no merge.

### Local verification (measured, one run; Apple M5, macOS 27.0.1, CPython 3.12.16, locked environment)
| Command | Exit status | Result |
|---------|-------------|--------|
| `uv sync --locked` | 0 | environment from `uv.lock` |
| `uv run pytest -q` | 0 | 266 passed (about 14-17 s) |
| `uv run ruff check .` | 0 | All checks passed |
| `uv run ruff format --check .` | 0 | 75 files already formatted |

No experiment scripts were re-run: the change affects reporting edge cases only, and EXP-001/002/003 data are preserved unchanged. CI for the final head follows once observed.

### CI for the numeric-range fix (implementer-observed)
- Run [45664213878](https://github.com/sergthedev/axiom-local/actions/runs/45664213878) on head `afaabf8`: `test (macos-latest)` passed (266 tests in 16.96 s) and `test (windows-latest)` passed (266 tests in 10.57 s),
  CPython 3.12.x on both runners; locked install, lint, format check and pytest only. Observed from the run logs by the implementer, not yet re-verified by the reviewer; the entry's own commit is documentation-only with its own CI run.

## 2026-11-25 — Issue #3: verification engine (Analysis Passport and replay)

### Starting state and authorization
- PR #6 (Issue #2) was accepted by the technical lead at head `0b52b44c1532ea90f69fe17f902817da32f5f7c4`
  ([final acceptance](https://github.com/sergthedev/axiom-local/pull/6#issuecomment-7169639125)) and merged by the owner as
  `323620d0d8fe6a989a1d9c2cb18e549fd565aa83`. Reviewer-observed CI: run
  [45665324679](https://github.com/sergthedev/axiom-local/actions/runs/45665324679) on merge ref `12b6d69`, macOS job 139385821828
  (266 passed, 13.84 s) and Windows job 139385822124 (266 passed, 9.38 s), CPython 3.12.10, lint and format passed; the lead also
  reported `main` as protected with both required checks. Issue #2 is closed. (Recorded here as reported by the lead; not
  re-inspected by the implementer.)
- The owner authorized Issue #3 in the project thread. Branch `feat/issue-3-verification-engine` from `323620d`.
- Read: Issue #3 body, [DR-001 note](https://github.com/sergthedev/axiom-local/issues/3#issuecomment-7166468157),
  [DR-001 + DR-002 decision](https://github.com/sergthedev/axiom-local/issues/3#issuecomment-7167524679), the PR #6 acceptance,
  and the [Issue #5 research positioning](https://github.com/sergthedev/axiom-local/issues/5#issuecomment-7170027058).
- Not done on purpose: AX-01, AXBENCH, training, Studio UI, regression, forecasting, PROV/RO-Crate, offline (network-disabled)
  rehearsal, Windows packaging. No Core contract change: the four fingerprints, `execute`, `AnalysisResult` and
  `environment_info()` are reused unchanged.

### Implementation (commit `26eb769`)
- `environment` (manifest `axiom.environment/1`), `passport` (`axiom.passport/1`), `_worker` + `replay` (fresh-process analysis,
  replay, classification, passport comparison), `agreement` (criteria `axiom.agreement/1`), exact rational ARI in `partition`,
  CLI `python -m axiom env|analyze|replay|compare`, example profile JSON. ADRs 0007 and 0008.
- Defects found while testing and fixed before commit: (1) `build_passport` aliased the plan object between `inputs` and the result
  core, so a test edit of one changed both; fixed with independent copies. (2) The replay summary first reported `plan_identity: pass`
  when the engine had rejected the data before reaching the plan check; it is now `not_run` when not reached.
- Observation: on the development Mac NumPy uses Apple Accelerate, which threadpoolctl does not list; the manifest reports BLAS
  thread control as unverified instead of single-threaded.

### Pre-registration (commit `f163b41`) and experiments
- EXP-004 and EXP-005 pre-registrations, ADR 0008 criteria and the scripts were committed before the measured runs. A one-replay
  smoke run of the EXP-004 script preceded the pre-registration (stated in it); its output was not kept.
- **EXP-004** at `f163b41`: 200 of 200 fresh-process replays byte-identical (ten plans x 20), every mutation and malformed-input
  criterion met; 0 failures. See the manifest.
- **EXP-005**: reference passports written at `f163b41` on the Mac (their result hashes equal the EXP-004 references); a local
  self-comparison against them gave 10 of 10 `exact_match` in the same environment (a sanity check, not part of EXP-005). The
  cross-platform result comes from the pull request CI and is recorded in the EXP-005 manifest.
- The new CI step is report-only: it prints the comparison and exits non-zero only if a scenario cannot be run.

### Documentation carry-forward from the Issue #2 acceptance
- ADR 0006 amendment 3: representability rules are a conservative reporting policy, not exact statistics; a power-of-two round trip
  does not make downstream floating-point operations exact. ADR statuses remain Proposed until owner acceptance.
- The initial PR #6 summary mentioned NumPy quartiles and unverified branch protection; both are outdated (quartiles are exact
  rationals since amendment 1 of ADR 0004; the lead later observed `main` protected). The merged PR text was not edited.
- The README tagline ("powered by a specialized language model") may read as if a trained model exists. The lead proposed
  owner-approved wording in the Issue #5 comment; it was **not** changed here because it needs the owner's decision.
- Experiments index now lists EXP-002 and EXP-003, which were missing.

### Local verification (measured, one run; Apple M5, macOS 27.0.1, CPython 3.12.16, locked environment)
| Command | Exit status | Result |
|---------|-------------|--------|
| `uv sync --locked` | 0 | environment from `uv.lock` (unchanged; no new dependency) |
| `uv run pytest -q` | 0 | 327 passed in about 40 s (266 existing + 61 new; the fresh-process tests start about 30 interpreters) |
| `uv run ruff check .` | 0 | All checks passed |
| `uv run ruff format --check .` | 0 | 95 files already formatted |
| `uv run python benchmarks/issue3_replay_benchmark.py --runs 20` | 0 | EXP-004 |
| `uv run python benchmarks/issue3_cross_platform.py --write-reference ...` | 0 | EXP-005 reference |

### First PR CI run (implementer-observed)
- Run [45675071394](https://github.com/sergthedev/axiom-local/actions/runs/45675071394) on head `8b4d84b`: `test (windows-latest)` **failed**: 326 passed, 1 failed
  (`test_compare_passports`). Cause: a **test defect**: the test simulated "another environment" by setting `os.system` to `"Windows"`,
  which is the real value on the Windows runner, so the environments were equal and the comparison mode was correctly
  `same_environment_exact`. The test now uses a value that differs on every runner; the engine was not changed. Because the
  tests failed, the EXP-005 step did not run on that job.
- `test (macos-latest)` was **cancelled** without being assigned a runner (no steps ran; started 18:25:52Z, cancelled 18:40:54Z).
  Not caused by the change; recorded as an infrastructure event.

### Second PR CI run and EXP-005 (implementer-observed)
- Run [45677769454](https://github.com/sergthedev/axiom-local/actions/runs/45677769454) on head `031360b` (merge ref `ef0b84b`): `test (windows-latest)` passed
  (327 tests in 48.31 s, CPython 3.12.10, win32) and `test (macos-latest)` passed (327 tests in 81.48 s, CPython 3.12.10, darwin); lint and format
  passed on both (95 files).
- EXP-005 step: **10 of 10 scenarios byte-identical** to the Mac reference on both runners. Finding: on Windows the `uv.lock` and engine-file digests
  differ from the reference (most likely CRLF conversion at checkout; not verified), so the manifest reports a different environment for identical
  code. Recorded as a limitation of ADR 0007; not changed in this PR, to keep the measured code fixed after the experiment.
- CI run [45679448835](https://github.com/sergthedev/axiom-local/actions/runs/45679448835) on the evidence-only head `3172cdc` also
  succeeded on both runners (observed after the review was posted).

## 2026-11-25 — Issue #3, PR #7: technical review response (B1-B3, Windows digests)

### Review and reproduction
- [Technical review](https://github.com/sergthedev/axiom-local/pull/7#issuecomment-7171558913) of head `3172cdc`: changes
  required (B1 resource policy, B2 strict structure and structured errors, B3 environment classification and evidence
  precision; Windows checkout digests). Static counterexamples, not executed by the reviewer.
- Reproduced on `3172cdc` before any change, with a scratch script (not committed) using the test helpers:
  - B1: a re-sealed passport with `max_bytes` x1000 and `max_cluster_work` 1e30 passed all integrity checks, was
    dispatched to a worker with `max_bytes` 33,554,432,000 and replayed as `exact_match`; `timeout=inf` crashed with
    an unstructured `OverflowError`.
  - B2: a re-sealed passport with an invented verification entry, `dataset_format` `axiom.dataset/999`, a non-hex
    `raw_sha256` and `n_rows` -5 loaded and passed all five integrity checks; two identical passports with result block
    `{"nonsense": 1}` compared as `exact_match`; `1e999` parsed to `inf`; a passport with `result: []` raised
    `AttributeError` in `replay`; opposite largest floats gave `abs_diff = inf` and a report that `allow_nan=False`
    could not serialize.
  - B3: equal `unavailable` package markers plus two `unverified` probes gave no environment difference; pools at 8
    threads versus 1 gave no difference; Accelerate reported `unverified` while the probe read `verified_single_thread`.
  - All counterexamples were confirmed.

### Corrections (commit `fd61eb6`)
- B1: `replay(..., policy=DEFAULT_LIMITS)` rejects recorded limits above the trusted policy (`limits_exceed_policy`)
  before any worker; runs in [1, 100], timeout finite in (0, 3600] s, `Limits` validated; passport text bounded at
  64 MiB before parsing (`VerifyError` / `PassportError`, CLI exit 2).
- B2: new `src/axiom/passport_schema.py` (full nested validation, depth, finiteness, vocabulary, per-operation result
  shape); `integrity_checks` adds `result_consistency` and `verification_record` and checks versions, row count and
  operation/plan agreement; `abs_diff` is `null` beyond the binary64 range.
- B3: `compare_environments` (verified_same / unverified / different; nested unknowns, `None`/`"unknown"` versions and
  `unverified` statuses are unknown; thread variables, pools, probe and BLAS visibility compared);
  `exact_environment_unverified` mode keeps byte identity; per-run run id, environment status and worker thread
  evidence; `native_thread_policy` check; partial runs never pass; the CI comparison script reports completeness and
  exits 1 if any scenario was not compared.
- Tests: `tests/test_review_regressions.py` (55 tests), four existing tests adapted to the new semantics (environment
  modes; one forged-plan test split into an integrity failure and a consistent-forgery test). The Core contract and
  `axiom.agreement/1` are unchanged.
- Local: `uv sync --locked`; `uv run pytest -q` 384 passed (68 s); ruff check and format clean (100 files).

### EXP-006 (pre-registered in `fd61eb6`)
- Part R (local, clean `fd61eb6`): 200 of 200 `exact_match`, 200 distinct stored run ids, per-worker evidence; mutations,
  malformed input and A1-A3 met. One smoke run of the uncommitted script preceded the pre-registration (stated there).
- CI run [45683518798](https://github.com/sergthedev/axiom-local/actions/runs/45683518798) (merge `6074227`): 384 passed on
  Windows (77.88 s) and macOS (90.12 s). D1 confirmed the CRLF hypothesis (`core.autocrlf=true` on Windows; 28 files
  differing only by LF -> CRLF; blob digests equal to macOS). Part X: 10 of 10 `exact_match` on both runners against the
  EXP-005 reference, reports complete.
- `.gitattributes`: `*.py text eol=lf`, `uv.lock text eol=lf` (pre-registered decision after D1). No blob changed
  (all were LF already).
- Historical evidence kept: EXP-004 and EXP-005 results unchanged; a correction note narrows the EXP-004 per-worker
  thread statement (C-025); EXP-005 notes the commit/content distinction and the confirmed cause.
- CI run [45685214061](https://github.com/sergthedev/axiom-local/actions/runs/45685214061) (head `8310baa`, merge `efa20ba`):
  384 passed on Windows (86.24 s) and macOS (103.28 s), lint and format passed. EXP-006 D2 met: no hashed file differs from
  its blob on either runner; engine digest `4b904d42…` and lock digest `0591cb58…` identical on both. Part X again 10 of 10
  `exact_match` per runner.

## 2026-11-25 — PR #7 final review: residual B1 and final audit (Issue #3)

Input: the [final technical review](https://github.com/sergthedev/axiom-local/pull/7#issuecomment-7172653455) of head
`e8a9f57` (accepts B3 and the Windows fix; B2 substantially addressed; one blocker: residual B1) and the owner's request
for a comprehensive final audit of AXIOM Verify.

### Reproduction on `e8a9f57` (before any change; safe scale only, no OOM-sized allocation)
- Residual B1: re-sealed example Cluster passports claiming `k` (result only) gave a peak traced allocation in
  `integrity_checks` of 0.02 / 3.99 / 39.99 / 79.99 MB for `k` = 10 / 10^5 / 10^6 / 2 x 10^6. With `max_k` also raised,
  `replay` reached 40.0 MB before returning `integrity_mismatch` (integrity ran before the policy) and
  `compare_passports` 40.0 MB; no worker was started. Confirmed.
- Other findings of the audit, each confirmed: `replay(timeout=10**400)` raised `OverflowError`; a passport whose text
  contains the escape `\ud800` loaded and then raised `UnicodeEncodeError` in `integrity_checks`; integers of 5000
  digits in API objects raised `ValueError` when hashed; a re-sealed passport with an added empty cluster passed all
  seven integrity checks and `compare_passports` raised `KeyError` while realigning labels; error messages quoted whole
  rejected values; with `PYTHONIOENCODING=cp1252` (the locale encoding of a redirected stdout on a Windows runner)
  `python -m axiom analyze` with a column named `温度` exited 2 with `UnicodeEncodeError`; status `ok` worker responses
  missing fields, worker errors given as text, and unreadable result text would raise in the parent; the worker's
  `git status` may refresh the repository index; `None` or NUL data paths raised `TypeError`/`ValueError`.
- Audited without a finding: the worker timeout kills the child and `subprocess.run` waits for it (now tested with a
  real worker); plan text is already bounded and rejects surrogates (Core); environment classification never treats
  unknown as equal; agreement tolerances are inclusive as documented (now tested at the boundaries); report sizes are
  linear in the documents.

### Corrections (commit `ab33266`)
- `passport.py`: cluster checks enumerate existing entries, `k` against the validated plan and recorded `max_k`, labels
  counted in a dictionary, features compared once per cluster against one set; result checks `not_run` when the plan
  or limits are invalid; empty clusters and false postconditions are failures; problem messages bounded; passport text
  must be str/bytes and valid Unicode.
- `passport_schema.py`: integers in the signed 64-bit range, no unpaired surrogates in strings or keys, quoted values
  and paths shortened to 64 characters.
- `replay.py`: trusted policy before integrity; overflow-free timeout check; data path validation; worker response
  shape check (`bad_output` / `crashed`); unreadable result text is a failed run.
- `agreement.py`: realignment only if every observed cluster id is a label; compact shape differences.
- `__main__.py`: UTF-8 bytes with LF to stdout and `--out`. `environment.py`: `git --no-optional-locks`.
- Tests: `tests/test_final_audit.py` (73 tests; 53 failed when run against the `e8a9f57` sources, the rest are
  boundary and termination tests that passed before too); one existing test changed (`10**30` is now outside the
  64-bit range, so the oversized-limits test uses `2**62` and asserts that `10**30` is rejected structurally).
- Local: `uv run pytest -q` 457 passed (47 s); ruff check and format clean (104 files).

### EXP-007 (pre-registered in `ab33266`, run once on the clean commit)
- S: 30 of 30 `exact_match`, all four families, distinct run ids, per-run evidence. B: peak traced allocation at most
  19,698 bytes for claimed `k` up to 2^63 - 1, no worker started, policy before integrity. P: parse memory linear; at
  most 25.2 times the text (empty objects); 1.6 GiB at the 64 MiB cap is an extrapolation and an open limitation.
- Negative result kept: the parse amplification is not reduced by this change.
- CI run [45692893944](https://github.com/sergthedev/axiom-local/actions/runs/45692893944) (head `c597e7a`, merge
  `9391082`): 457 passed on macOS (131.73 s) and Windows (79.97 s); lint and format passed (105 files); engine digest
  `b0e2c5e4…` and lock digest `0591cb58…` on both runners; no hashed file differs from its blob; cross-platform report
  complete with 10 of 10 `exact_match` on each runner. EXP-007 part C met.

## 2026-11-25/26 — Issue #4, Phase 3A: router contract, Guard, AXBENCH, rule baseline, model environment

### Authorization and starting state
- The owner authorized the start of Issue #4 and ratified ADRs 0007 and 0008 in a project-thread message on
  2026-11-25 (not a GitHub comment). Statuses updated in both ADRs and the ADR index; their text is otherwise
  unchanged.
- Baseline: accepted `main` `d7c4c8e882f9d45155a118b36dface2b2366ca94` (PR #7 merged). Branch
  `feat/issue-4-axbench-guard`. Read: Issue #4 with the DR-003, DR-004 and DR-005 reviews and the Verify acceptance
  (REF-031), `AGENTS.md`, ADRs 0001-0008, evidence files.

### Design choices (details in ADRs 0009-0012)
- New code lives in `src/axiom_router` and `src/axbench`, not in `axiom`, because the engine digest (ADR 0007) is
  computed over every `.py` file of `axiom`; Core identities and the Core contract are unchanged. A test checks that
  importing `axiom` loads neither package and that neither imports an ML library.
- The model environment is a separate uv project (`envs/model`) instead of a dependency group, so the Core `uv.lock`
  digest recorded in passports and the Windows CI do not change.

### Failures and corrections during development (kept for the record)
- Two `.DS_Store` files were committed in the first local commit; the unpushed commit was amended to remove them and
  `.DS_Store` was added to `.gitignore` (no pushed history was rewritten).
- Generator: column-free templates produced duplicates (fixed by a per-split (text, instance) key and global
  cross-split text uniqueness); mixed-language rendering was infeasible for some lineages (allowed cross-language
  generic mentions); hierarchical rounding gave the validation split only 2 REJECT examples of one reason (replaced by
  exact interleaved marginal allocation); a capitalization rule broke Turkish dotted/dotless i (removed).
- Rule router contamination: an audit found 81 rule cues that occurred only in validation or test templates, plus a
  few word-list entries; they were removed and the audit (`axbench.contamination`) is now a test that must return no
  finding. Rule development then continued on the train split only (final train result 400 of 400). The held-out
  template words were read by the audit; no router was scored on held-out examples before EXP-008.
- The Wilson expectation first written in a unit test (83/100) was wrong by hand; the test now uses SciPy
  `binomtest(...).proportion_ci(method="wilson")` as the reference. `audit` crashed on an empty split (`max()` of an
  empty sequence); fixed.

### EXP-008 (pre-registered in `409b46c`, run once on `857d4ee`)
- All criteria met: corpus bytes regenerate exactly; audit passed with zero cross-split components and maximum
  cross-split Jaccard 0.4833; no contamination finding; 160 of 160 valid rule outputs; 0 dispatches.
- Rule baseline on validation: 72 of 160 semantic exact match (45.0 %; cluster bootstrap 28.5-62.5 %); 0 of 21
  Compare requests correct (every validation Compare phrasing was unknown to the train-only cues); 26 wrong executable
  proposals, all held at confirmation. Train (development reference): 400 of 400.

### Model environment investigation (2026-11-26)
- Hugging Face API and pinned files of Qwen3-0.6B and Qwen3-1.7B fetched with `curl` into a scratch directory
  outside the repository (configs, tokenizer configuration, licence, model card; no weights): REF-032, REF-033.
- PyPI metadata of `mlx`, `mlx-lm`, `mlx-metal`: REF-034. Pins: mlx 0.32.4 and mlx-lm 0.32.2 (the newest mlx, 0.32.5,
  was one day old and was not chosen). The model lock uses `exclude-newer = 2026-11-12` (two weeks) except for the
  Core pins, which are reviewed in the main lock; the first lock without that cut-off had picked a one-day-old
  `regex` and `transformers` 5.24.1.

### First PR CI run (implementer-observed)
- Run [45704135434](https://github.com/sergthedev/axiom-local/actions/runs/45704135434) on `d47364b`: macOS passed;
  Windows failed 1 of 599 tests: `test_seal_writes_verifiable_test_outside_repo`. Cause: `seal` wrote `test.jsonl`
  in text mode, so Windows translated LF to CRLF and the file no longer matched the hash of the LF text in `SEAL.json`.
  A real defect that would have made a sealed test unverifiable on Windows. Fix: `test.jsonl`, `SEAL.json` and
  `PROVENANCE.json` are written as bytes.

### Model environment install and source reading (2026-11-26)
- `uv sync --locked` in `envs/model` took more than 20 minutes on the home connection (the 78 MB `mlx-metal` wheel was the
  slowest download); exit 0. Import probe: mlx 0.32.4, mlx-lm 0.32.2, transformers 5.22.2; `Device(gpu, 0)`, Metal
  available, a 3-element computation returned 14.0; `mlx_lm.models.qwen3` present.
- Reading the installed MLX-LM source (REF-035) found two template issues for the protocols: inference must pass
  `enable_thinking=False` explicitly, and `--mask-prompt` puts the empty think block into the trained completion.
  Both are recorded in ADR 0012 and EXP-010; neither has been measured with the tokenizer yet.
- CI run [45705966013](https://github.com/sergthedev/axiom-local/actions/runs/45705966013) on `e0c91bd`: macOS and
  Windows passed (tests, lint, format, report-only cross-platform step).

### PR #8 review response (2026-11-26)
- Review of head `51a6a3a` by the technical lead
  ([comment](https://github.com/sergthedev/axiom-local/pull/8#issuecomment-7175525079)). Each finding was reproduced
  on `51a6a3a` with a scratch script outside the repository before any fix. Observed: a candidate produced for one
  dataset and reviewed after `set_dataset` to another opened `awaiting_confirmation` with the new dataset's columns
  (`debt`, `score`); the same happened after a same-schema data change; a non-ASCII confirmation digest raised
  `TypeError` from `hmac.compare_digest`; a CLARIFY with the right reason and a nonexistent column id scored
  `exact_match` true with `semantic_valid` false; a duplicate prediction id silently replaced the first prediction
  and an unknown id was ignored; a REJECT class with support 1 and no predictions had F1 `None` and was left out of the
  macro F1.
- Fixes: Guard policy 2 with request contexts (ADR 0010 revision 2); scorer and harness 0.2; corpus versions,
  `freeze` and seal 0.2 (ADR 0011 revision 2). One existing Guard test assertion changed deliberately: an empty digest
  and an over-long token are now `malformed_confirmation` instead of `digest_mismatch` / `unknown_token`.
- During test writing: an evaluator flow-through assertion was too weak and relied on a key absent from CLARIFY
  predictions (KeyError); replaced by scoring the corrected and the original gold directly. An owner-lineage test
  template used the slot name `{features}` instead of `{feats}`; fixed in the test.
- The audit command now reads the committed files; its output is byte-identical to the committed `AUDIT.json`.
- EXP-011 (pre-registered in `5519973`, run once): the 160 EXP-008 predictions under scorer 0.2 gave identical
  metrics; the frozen rules reproduced all 160 raw outputs. EXP-008 files were only read.
- EXP-012 (exploratory, train only, run on `a2c50e1`): the Compare cue vocabulary of the rules is lineage-specific.
  The earlier log line on EXP-008 ("every validation Compare phrasing was unknown to the train-only cues") was a
  reading of validation results; EXP-012 gives the train-only mechanism and does not confirm it on validation.
- EXP-009 protocol revision 2 (still before any model prediction): safety stop, eligibility, 5-point margin with a
  paired cluster-bootstrap condition, 20 % informativeness floors and a default fallback to Qwen3-0.6B.
- The lead's AI pass over the Turkish batch is recorded as AI review only; no example was changed. No model was
  downloaded, loaded or run; nothing was trained; the final test was not generated, read or scored.

### Annotation decision and first frozen corpus (2026-11-26)
- PR #8 was merged by the owner (`ba05b15`) after the lead's technical acceptance of the infrastructure. The owner then
  delegated the annotation review to the technical lead AI; its decision
  ([comment](https://github.com/sergthedev/axiom-local/issues/4#issuecomment-7185793594)) asked for an explicit
  AI-review provenance path instead of `--human-review`. Work continues on a new branch from `ba05b15`.
- `freeze` 0.2 gained `--ai-review-authorization`; corrected requests now require reviewed `corrected_tags`. Existing
  tests were adapted to the manifest key `review` (previously `human_review`).
- Row 24 (`validation-0025`): Core Inspect returns only `n_total`, `n_valid` and `n_missing` for text columns, so the
  decision's fallback wording without category counts was chosen before the freeze. Row 9 (`train-0235`): the new
  mention `deneyim yılı` keeps its diacritics, so the `diacritics_stripped` tag was removed; the other tags of the
  three corrected examples still apply.
- The transcribed requests were compared programmatically with the decision text (exact matches; row 24 equals the
  first wording with the fallback clause substituted).
- Freeze passed; full audit (with the in-memory development test split) passed; a record-by-record comparison with the
  draft found content changes only in the three corrected examples, identical gold everywhere and
  `human_review: "none"` on all 560 records; the contamination audit returned no finding.
- EXP-013 (pre-registered in `b9f5d2e`, run once): rules 73 / 160 on the frozen validation split; only
  `validation-0037` changed outcome. No model was downloaded, loaded or run; nothing was trained; no test split was
  sealed or read. Sealing is left to the owner.

### Phase 3B: EXP-009 preparation (2026-11-26)
- The owner sealed the final test privately ([seal record](https://github.com/sergthedev/axiom-local/issues/4#issuecomment-7186347486))
  and authorized downloading both pinned checkpoints and executing EXP-009 only. New branch from `6d887f9`.
- Repository, corpus hashes and the Core lock verified; `envs/model` reported outdated only because the editable
  `axiom-local` needed reinstalling after main moved; resynced with `uv sync --locked`.
- Both checkpoints provisioned with `provision.py` (0.6B in 1 min 16 s, 1.7B in 3 min 6 s); every published hash
  matched and an independent re-hash agreed.
- Wrote the runner (`envs/model/exp009_run.py`), the analysis (`benchmarks/issue4_exp009_analyze.py`), the selection
  rule as code (`axbench.selection`) and stop-rule bookkeeping (`axbench.runwatch`), with tests.
- Train-only smoke runs (3 train examples per model, battery power, harness check only): the untuned 0.6B wrapped
  its JSON in a code fence and produced non-contract slots on these train examples; the 1.7B decoded at about
  30 tokens/s on battery. These observations are not results and did not change any rule.
- Reading the installed MLX-LM showed that generation stops on the EOS set loaded from the checkpoint
  (`<|im_end|>` and `<|endoftext|>`), not on the end-of-turn token alone; recorded as operational definition D1.
- The protocol leaves 16 measurement details open (stop tokens, latency, warm-ups, sampling of swap and pressure,
  slowdown window, repeatability subset, run order); they are fixed in `PRERUN.md` before any validation prediction
  and submitted for review.

### Phase 3B: EXP-009 execution (2026-11-26)
- Before any validation prediction, the lead's pre-run review
  ([comment](https://github.com/sergthedev/axiom-local/pull/10#issuecomment-7186773178)) asked for five changes,
  all implemented in `995ae3f` with regression tests and PRERUN revision 1:
  - swap growth measured from one baseline per process taken before loading, with checks after load, every warm-up
    and every request;
  - mains power and normal pressure required before every process, and no battery override;
  - `MemoryError` stops the run whatever its message;
  - eligibility judged over the main and all five fresh processes;
  - strict record validation and integrity checks before the selection rule.
- A train-only `check` of the full process frame showed that `getrusage` RSS does not track MLX's Metal memory: the
  1.7B had 1.09 GB RSS against a 3.44 GB MLX load peak. This is reported, not corrected, because the protocol names
  RSS.
- The owner restarted the Mac and closed applications. Preflight passed: mains power, 0 bytes swap, pressure level 1.
- Attempt 1 (08:49-09:50 UTC): the 0.6B main and fresh processes completed. The 1.7B main was killed after 598 of 600
  repeat records. No stop rule had fired and the Mac had not rebooted. The likely cause is that the background job
  ended with the Claude Code session that owned it. The attempt was archived with file hashes and an interruption
  record (`ATTEMPTS.md`).
- The lead approved one full 1.7B rerun under D19
  ([comment](https://github.com/sergthedev/axiom-local/pull/10#issuecomment-7189459615)). Attempt 2 ran detached
  (new session, `nohup`, `caffeinate -i`), from 10:32 to 11:22 UTC, with exit status 0 and all six processes
  completed.
- Raw outputs were committed unscored (`6d4da72`). The analysis then gained accepted and archived attempt inputs
  (`b2586da`, no scoring change) and ran once.
- Results: exact match 0.6B 0, 1.7B 12, rules 73 of 160; schema-valid 2 and 53; 0 dispatches. Qwen3-1.7B was selected
  by rule 5 (+31.9 pp schema validity, interval +20.7 to +44.9). The archived 1.7B attempt's validation outputs are
  byte-identical to attempt 2 on all 160 requests.
- The final test was not accessed. Nothing was trained.

### AXBENCH-TR v0.2 draft: acquisition and corpus (2026-11-27)
- New package `src/axbench_tr` (acquisition, real-schema inventory, generator, adapters, validator, contamination
  checks). The deterministic engine, `axiom_router` contracts, `src/axbench` and EXP-010 were not changed.
- 35 sources were surveyed; 21 were downloaded (raw files stay outside Git with SHA-256 in `ACQUISITION.json`).
  The proxy allowlist was widened step by step with the owner's approval; no access restriction was bypassed.
- Failures found and fixed while building: TCMB archive 404 for some dates; the Cognipeer parquet needed an
  optional `pyarrow` (build-time only); templates that echoed v0.1 phrasing (caught by the contamination check);
  column collisions in `inspect all` records; a year column treated as a measure; ambiguous partial column names;
  vacuous test assertions; a UTF-8 byte-order mark leading 95 train records' first header (stripped, tested).
- The validator, mutation-tested, refuses the build on any problem. Result: 8,625 records, 0 problems.
- Not done: TÜİK, EVDS, ILOSTAT, IMF and İBB data; human review; the sealed-test overlap check (never accessed);
  any training.
- GitHub write access returned 403 in this environment, so the branch was committed locally first.
- Full suite in this container: 720 passed, 4 to 5 failed in `tests/test_replay.py` and
  `tests/test_review_regressions.py` (fresh-process replay and environment metadata; the set varies between runs).
  The same files fail with 5 failures on an untouched `origin/main` here, so they are environmental, not caused by this
  branch; they were not investigated. All 26 new tests pass.

### AXBENCH-TR pre-training clearance work (2026-11-27, after Issue #12 and PR #13)
- Draft PR #13 opened against Issue #12 after GitHub authorization returned.
- First CI run on the PR: macOS passed all tests; Windows failed `test_committed_corpus_matches_manifest_and_validates`
  because Git converted line endings of `train.jsonl`. Fix: `.gitattributes` rules `-text` for
  `data/axbench-tr/**/*.{jsonl,json,csv}`, matching `data/axbench`.
- Replay failures: the environment fingerprint sorts `detected_pools` by API and prefix only; NumPy and SciPy ship two
  OpenBLAS builds with the same prefix, so their order differs between fresh processes. Adding `version` to the sort key
  gave 74 of 74 passes in 3 runs; the change was reverted (engine rule) and is proposed separately.
- Defect found by the review-sample work: 8 finance negatives began with list numbers ("40. ...") copied from the
  source text; the adapter now strips them. The corpus was rebuilt (counts unchanged) and hashes recorded again.
- `base_commit` in the corpus manifest is now the merge base with `origin/main`, so the manifest does not change when
  the branch gets commits. Two consecutive builds were byte-identical.
- Added: reproducible 300-record Turkish review sample and protocol; licence evidence (8 pages, hashed, excerpts);
  near-duplicate audit; token gate and per-example lengths; MLX export; tests (33 in `tests/test_axbench_tr.py`).
- Sealed test: not accessed and its contamination command not run, per the owner.

### AXBENCH-TR revision 1 after the technical review of PR #13 (2026-11-27)
- The review accepted the draft as acquisition evidence only. Blocking defect confirmed: the adapters derived a plan
  from SQL shape, so SUM (not a Core kernel), value filters, rankings and wrong measures became labelled PLANs.
  Fix: `axbench_tr/intent.py` keeps an upstream row only if the whole request is a plain average, minimum or maximum
  question matching the bound columns; nothing is relabelled. Exclusions and reasons are in `AUDIT.json`.
- Splits: schema fingerprints (normalised column names and kinds) and table families are now checked across all
  origins; an upstream schema shared by domains of both splits is used in one split only (5,223 rows excluded);
  one validation lineage was removed for a cross-split lexical near-duplicate at cosine 0.9. The audit says plainly
  that this is not semantic deduplication.
- SRC-N03 is quarantined (MIT tag versus Apache badge); nothing from it is in v0.2-rev1. No blanket MIT: per-origin
  licences, Apache-2.0 and CC BY 4.0 texts in `data/axbench-tr/LICENSES/`. The committed economic CSVs were scanned for
  private fields; one CSV with contact details was removed. Documentation no longer calls the Cognipeer tables real.
- The draft (8,625 records) is preserved unchanged under `v0.2-draft/` with a README; `v0.2-rev1/` has a new seed and
  a new 390-record review sample (300 Turkish) with predeclared gates and a second-review protocol.
- Reproducibility: an isolated locked environment (`envs/data`, pyarrow, tokenizers, jinja2) rebuilds the corpus; the
  raw files are verified against `ACQUISITION.json` before a build, which stops on a mismatch; two builds, one in
  each environment, were byte-identical. A first isolated rebuild differed only because my snapshot predated two
  code edits, not because the build is unstable.
- A comparison that "passed" while the build had crashed (system Python lacked scikit-learn, files not rewritten) was
  caught by checking file modification times and redone with the project environment.
- Token statistics now verify the pinned tokenizer hashes, encode the whole sequence jointly, and report boundary
  straddles (0) and separate-versus-joint differences (0).
- EXP-TR02: reading mlx-lm 0.32.2 showed the stock trainer truncates silently, reports loss-token throughput, validates
  one update early and supervises the empty thinking block. A new independent harness (`training/tr02/`) fixes each,
  with immutable input hashes, an exact schedule (smoke: 400 rows once = 400 microsteps = 100 updates), separate
  MLX-peak and RSS rules, a supervisor and 21 tests. No model was loaded; PR #11 was not touched.
- Not done: human review, independently authored held-out tasks, the separate replay-fingerprint PR (prepared after
  this PR, from `main`, as its own draft), the sealed-test check (not accessed), any training.

### AXBENCH-TR revision 2 after the second technical review of PR #13 (2026-11-27)
- The review accepted the progress and asked for a focused harness revision and no-weight tests, without widening
  scope. Nothing was trained or loaded; the sealed test was not accessed; PR #11 was not touched.
- Corpus gates: the English gate no longer accepts one extra modifier or 5-character stem prefixes (whole-word stems;
  negation, "only", "except", ranking and quantifier words excluded). A first Turkish boundary pattern (`ama\b`) also
  matched "ortalama"; the bug was caught by the corpus tests and fixed with `\bama\b`. The Turkish gate still does not
  check the translated measure or group, so the 97 Turkish external PLANs are tagged `translation_unverified` and
  quarantined from product training; mutation tests cover the English gate and document the Turkish limitation.
  Rebuild: 7,269 records (569 external, from 732); the corpus, review sample, token statistics and all documents were
  regenerated. The probe and smoke now draw only rights-cleared `synthetic_template` rows (Gretel terms and the SRC-N03
  conflict remain open).
- Harness blockers fixed in `training/tr02/tr02.py`: the stop rules now audit every event (validation, load and done
  included), the exact event order, finite and in-range values, the final MLX peak, exact iteration indices, a finite
  positive iteration rate, the optimizer step count, the LoRA tensor count and shapes (from the checkpoint config) and
  a changed, non-zero saved adapter whose files the supervisor re-hashes; the reload is a supervised phase with hash and
  tolerance checks; all ten EXP-009 checkpoint files are pinned by size and SHA-256 with extra-file rejection, plus
  package, offline and clean-tree-at-the-approved-commit checks, all run at execution time in the supervisor and the
  child; the baseline is taken before the child starts; fresh output and supervisor directories; the `ps` exit race,
  malformed events, interrupts and probe failures terminate the child in a `finally`; logs are never overwritten; a
  phase starts only after the previous phase's `COMPLETE.json`; padded and full-token rates are both reported;
  `collect-evidence` keeps the raw events in the repository.
- A finding from running the stock loss mask (`check-iterator`, CPU build): `default_loss` scores one extra target per
  row (the padding after `<|im_end|>`). The harness uses an exact-mask loss. The three tests that were skipped in CI
  (iterator and mask) pass in the MLX CPU build; they still do not validate the GPU path, so the M5 preflight is part of
  the protocol.
- A mistake caught while testing: my first events helper gave the validation events a lower MLX peak than the training
  reports, which the new monotonic-peak rule correctly refused; the helper was fixed, not the rule.
- Not done: human review, held-out authoring, the M5 preflight and the smoke (no approval), the sealed-test check.

### EXP-TR02 no-weight M5 preflight (2026-11-27, after the technical clearance of PR #13 at 96cbdf7)
- The review cleared only the no-weight preflight at the immutable head. It was run on the owner's M5 from a clean,
  isolated worktree at exactly that commit with the locked model environment and offline flags: export, `verify-inputs`,
  `verify-model` (hashing only), `check-data`, `check-iterator` for probe and smoke, `preflight probe`. All seven exited 0
  with no problems; memory pressure stayed at 1; no weights were loaded and `supervise`/`run` were not executed.
- The loss-mask finding from the CPU build holds on the M5: the stock `default_loss` counts one token more than the answer in
  every sample, the exact-mask loss equals the answer. The export hashes are byte-identical to the Linux export.
- Source-rights check of the selected rows: none uses an SRC-N01 (Gretel-derived) schema, but 23 smoke rows are on header
  layouts from SRC-O03, O04 and O05, whose terms are unverified. Recorded as an open point for the reviewer; no code changed.
- Evidence: `docs/evidence/experiments/EXP-TR02-feasibility-smoke/preflight/`. The record is transcribed from the report of
  the session that ran the commands; the raw logs stayed on the device.


### EXP-TR02 final licensing revision (2026-11-27, owner-authorized, no training)
- Trigger: the owner-authorized comment on PR #13 asked to resolve the 23 smoke records on schema sources with unverified
  terms (ECB 8 train, OECD 4 train and 1 validation, TCMB 10 train) and to verify the raw M5 logs behind the preflight record.
- Decision: restrict the probe and smoke to `synthetic_template` rows on table schemas from SRC-O01, O02 and O06
  (`RIGHTS_VERIFIED_SCHEMA_SOURCES` in `src/axbench_tr/export.py`). The ranking is unchanged, so each dropped row is replaced
  by the next-ranked eligible row of the same frame: 22 train and 1 validation rows changed; 378 train rows, 39 validation
  rows and all 20 probe rows are unchanged (the probe was already entirely SRC-O06).
- Evidence for the three sources was read for the exact datasets the subsets use and recorded in a new file,
  `data/axbench-tr/sources/LICENCE_EVIDENCE_ADDENDUM_1.json` (`python -m axbench_tr licences-addendum`); the original
  `LICENCE_EVIDENCE.json` is unchanged (a test pins its hash). WDI: the catalogue page labels the dataset CC BY 4.0; the
  World Bank site terms say content is non-commercial "unless otherwise stated", so the use rests on that dataset label,
  and no indicator-level override was found (several indicators are compiled from IMF, ILO, UN, OECD or Eurostat; their own
  terms were not read). Eurostat: general reuse permission with acknowledgement; the commercial-use exception list covers
  data for countries other than EU, EFTA and official acceding or candidate countries, and Turkey is a candidate country; the
  dataflow records name Eurostat as creator for the three datasets. İzmir: 93 packages (116 tables) used; 92 carry
  `Izmir-Metropolitan-Municipality-License`, whose licence URL is the page that states CC BY 4.0 unless stated otherwise, and
  one carries `cc-by`. A first draft of the addendum copied WDI `sourceOrganization` text containing a URL path that the
  repository's own privacy test matched as a local path; the URL text is now removed from that field (the raw bytes are
  still identified by their hash).
- Numbers after the change: smoke 400 train rows, 206,526 full tokens (212,704 padded), supervised answer tokens 10,530
  (train) and 1,069 (validation); smoke train rows by schema source O06 257, O01 133, O02 10; validation O01 28, O06 11, O02 1;
  probe unchanged (20 rows, 24,260 tokens). The export manifest, `ROW_IDS.json`, `smoke/train.jsonl`, `smoke/valid.jsonl` and
  `training/tr02/config.json` were re-pinned; `peak_probe` files are byte-identical to the previous export.
- Checks run on Linux (no weights): `verify-inputs`, `check-data`, `check-iterator` for probe and smoke (0 problems); ruff;
  62 harness tests with the MLX CPU build; 82 `axbench_tr` tests. Four replay tests that fail on this Linux host come from the
  pool-order defect fixed in PR #14 and do not touch this change.

### EXP-TR02 log verification and second no-weight preflight (2026-11-27, same review, no training)
- The original raw logs of the first M5 preflight (head 96cbdf7) were checked on the device against the transcribed record: no
  numeric discrepancy; SHA-256 of all nine originals measured twice with identical results. Sanitized copies (home directory
  prefixes and one Homebrew path replaced; no account or device names or credentials were present) were committed byte-exact
  in `at-96cbdf7-sanitized-logs/` after decoding the transported base64 here and matching every hash against the device's
  `REDACTIONS.json`. Facts the first record had taken from live terminal output and no log preserved (AC power, process check,
  OS and hardware, MLX device line, worktree status, checkpoint revision, `uv sync`) are listed in `LOG_VERIFICATION.md`.
- Code head d5f6cd5 passed CI on macOS and Windows before the second preflight was requested. The preflight ran once on the
  owner's M5 from a clean worktree at that exact commit: all seven steps (plus the logged `uv sync`) exited 0 with no problems,
  AC power and memory pressure 1, no other MLX or Python process, export hashes equal to the pins, no weights loaded,
  `supervise` and `run` not executed. This time the safety readings, export hash list and MLX device line were saved in
  `00_environment.txt`, and step 6's output was kept. One transport typo in one base64 block (a mangled word in
  `03_verify_model.log`) was caught by the hash check and the block re-sent; the committed file matches the device hash.
- Observed differences from the first run, as expected from the changed subset: smoke supervised answer tokens 10,530
  (was 10,534), new smoke mask samples; probe values identical.

### EXP-TR02 authorized sequence at d5f6cd5: probe stopped by the harness (2026-11-27, no training)
- The owner authorized exactly one probe, smoke and reload sequence at code commit d5f6cd5 (decision card in the project
  thread, 19:08 UTC). The authorization was recorded on the device before any model load; pre-launch checks, execution-time
  checks and the export hashes all passed.
- The first `supervise` launch was denied by the Mac's local permission control and not bypassed; after the owner's interactive
  approval the original command ran once. The weights loaded (MLX peak 3.44 GB), 32 LoRA tensors with 458,752 trainable
  parameters were attached, and the harness stopped with `lora_shapes_not_ok` before any update: it expects names starting with
  `layers.` and mlx-lm 0.32.2 names them `model.layers.`. P2 and P3 were not started; no retry, no code change.
- Reproduced the naming without weights on a tiny CPU Qwen3 model. The Linux unit tests did not use a real mlx-lm model object.
- Sanitized failure evidence was verified byte-exact against the device's hashes and committed under
  `docs/evidence/experiments/EXP-TR02-feasibility-smoke/runs/p1-probe-stopped-at-d5f6cd5/`. The README `collect-evidence`
  command only writes inside the repository and was not used on the clean execution worktree.

### Environment fingerprint: deterministic order of same-prefix native pools (2026-11-27)
- Symptom: on Linux, `tests/test_replay.py::test_replay_in_fresh_processes_is_byte_identical` and three tests in
  `tests/test_review_regressions.py` failed on untouched `origin/main` in a varying subset (5, 1 and 3 failures in three
  runs of the replay, regression and passport files).
- Cause: `environment._pools()` sorted `detected_pools` by `(user_api, prefix)`. NumPy and SciPy each bundle an OpenBLAS
  with the same prefix (`libscipy_openblas`) and different versions; threadpoolctl lists them in an order that varies
  between processes. The passport and the replay worker therefore recorded the two pools in different orders, and the
  list comparison classified the environments as `different`, which selects the cross-environment numeric mode.
- Reproducer: 20 fresh processes printing `_pools()`: 10 and 10 split between the two orders before the change, 20 of 20
  identical after it.
- Change: sort by every kept field, so the order is total. Regression tests feed all permutations of discovery order.
  Replay, regression and passport files: 0 failures in three runs after the change; the full suite passed (702).
- Note: a first check ran the worker from another checkout's editable install and still failed; it was repeated in a
  virtual environment synced for this branch.
- Review amendment (technical review of this PR): the sort key `tuple(str(p.get(k)))` still tied a missing field with an
  explicit `None` (and `1` with `"1"`), so two distinct retained dictionaries could keep discovery order. The canonical
  JSON of the dictionary is now the final tie-breaker after the unchanged primary order (`user_api`, `prefix`, then the
  other kept fields). Added permutation tests for absent versus explicit `None`, for `1` versus `"1"`, for a mixed set
  (API order preserved), and a test of a legacy passport recorded in discovery order: against the same environment
  captured now it is classified `different` on `threads.detected_pools` only, so the cross-environment numeric
  criteria apply and never the exact-bytes ones. No numerical kernel, tolerance, result hash or fingerprint schema
  changed. A reviewer-side reproduction of the Linux subprocess measurements has not been done.

### EXP-TR02 harness revision 5: name contract, tiny-model tests, evidence workflow (2026-11-27, no training)
- Owner authorization in the project thread (corrective engineering only, no training); the technical lead's task on PR #13
  set the scope. Baseline first: PR #13 conflicted with `main` after PR #14 merged, so GitHub started no CI on the evidence
  commit; `main` was merged into the branch (no rebase, no force-push, conflicts only in the three append-only evidence
  files, both sides kept) and CI went green on macOS and Windows at `2c8eac2` (run 46064296958).
- Fix: `expected_lora_shapes` now names `model.layers.N...` from the config and refuses other model types. Every call site
  was audited (initial attachment, saved adapter versus contract and versus live, reload versus contract; `build_rules` uses
  counts only) and `run_reload` gained a live-versus-saved tensor check. The `lora` event carries a bounded name and shape
  report. `config.json` is byte-identical to revision 4 (test).
- Reproduced the prefixed names on a real tiny Qwen3 before the fix, then wrote regression tests on a real randomly initialized tiny
  Qwen3 (no pretrained weights, no optimizer step) with the locked MLX and mlx-lm; skipped, not passed, where MLX is absent.
  mlx-lm's own `load_adapters` was read and refuses names that are not adapter parameters, which the tests use as an
  independent check.
- Evidence workflow: `collect-evidence` refuses missing runs and duplicate names and never copies weights; new
  `sanitize-evidence` with a redaction manifest; a documented separate evidence checkout (`.evidence-raw/` is git-ignored).
- Another session on the owner's Mac had started the same repair locally in parallel; it was stopped before any commit.
- M5 no-weight preflight at the frozen code head `ed4e75b` (CI green on macOS and Windows, run 46065804096): ten steps, each run
  once, all exit 0 (inputs, checkpoint inventory, data, probe and smoke iterator masks, `check-lora`, `preflight`, 13 tiny-model
  tests passed on the M5 with MLX 0.32.4); no model weights were loaded, nothing was trained, no sealed-test access. Sanitized
  logs and the record are in `docs/evidence/experiments/EXP-TR02-feasibility-smoke/preflight/` (`PREFLIGHT_NOWEIGHT_ed4e75b.md`,
  `at-ed4e75b-sanitized-logs/`); each file was matched against the device's hashes (one word-level transport typo and one
  duplicated fragment were caught by the hashes and resent). A new execution authorization is still required.
- Second authorized EXP-TR02 sequence at the frozen code head `ed4e75b`, run once on the owner's M5 (owner decision 2026-11-27 21:13Z,
  resumed by the owner's message 2026-11-28 00:25Z after the first launch was denied by the Mac's own permission control and
  nothing ran). Probe, smoke and reload all completed with valid `COMPLETE.json` files and no stop rule: MLX peak 6.20 GB, smoke
  124.1 s for 100 updates, about 1,670 full tokens/s, reload difference 3e-8. Evidence (commit `0800cd4`, 52 files, no weights) is in
  `docs/evidence/experiments/EXP-TR02-feasibility-smoke/runs/run5-attempt2-at-ed4e75b/`. The device session committed and pushed
  it itself, from a separate evidence checkout, because the owner asked to prioritize committing; this thread then verified all 50
  sanitized files against `REDACTIONS.json`, rescanned for private data, and cross-checked the numbers in `RUN_RESULT.md` against the
  raw events. The commit's git author name is the device account's git identity (not sanitizable after the push).

## 2026-11-28: EXP-TR03 research protocol preparation (draft; no training)

- Task: the technical lead's `EXP-TR03-PREP-50bea1f` (PR #13 comment 7235303471), authorized by the owner for preparation only.
  Branch `claude/project-thread-4j9rsl` was reset to the immutable PR #13 evidence head `50bea1f` (it held no work of its own) and
  carries only new files plus edits to index and evidence documents; the draft PR is based on the PR #13 branch. PR #11, PR #13's
  branch, the TR02 harness and every frozen module are untouched.
- Wrote `src/axbench_tr/tr03.py` (eligibility under the TR02 rights rule, inventory, split and shortcut audits, held-out layout
  availability, sizing, four empty human worklists, a human-gate checker that refuses AI rows), `training/tr03/` (config inherited from
  TR02 and tested against it, exposure schedule with a partial-batch rule, budget, fail-closed long-run monitor, thermal parser) and
  `docs/evidence/experiments/EXP-TR03-research-protocol/` with ADR 0013. 28 + 62 new tests with synthetic ledgers and event streams.
- One false alarm of my own audit was caught and fixed before commit: a first "label conflict" count (12 train, 7 validation) was column-id
  numbering (the schema fingerprint ignores column order), and the next version (2 and 2) was unordered `inspect_all` column lists; compared
  by column name with sets it is 0.
- Audit findings worth the lead's attention: only 5,091 train rows come from 87 templates; one World Bank layout family is 34.8% of
  train rows; only 5 licensed economic layouts are absent from the corpus and their column vocabulary overlaps training by 64% on
  average, which limits how independent human-authored economic evaluation tasks can be.
- Not done, by design: no model loaded, no driver written, no score of any system, no M5 preflight (none requested), no sealed-test or
  v0.1 evaluation access beyond counting request overlaps, no human review simulated.

### Revision: gate hardening and statistics (technical review PR #15 comment 7235630804; preparation only)

- The review found that my first gate checker was too permissive: G4 to G7 counted as true when a file merely existed (an empty
  JSON sufficed), row and template ledgers were not tied to the frozen worklists (blanks shrank denominators, repeated rows could
  inflate n, the second reviewer could be the first, adjudication was incomplete), the template gate expected only train
  lineages, and the training-id function ignored second reviews, adjudications, wrong-gold rows and rights. All confirmed by reading
  the code; I replaced that code with `src/axbench_tr/tr03_gates.py` instead of patching it.
- New rules: exact frozen worklists (identity cells, keys, header), owner-attested roster v2, explicit adjudication rule, language
  competence, frozen denominators, structural parsing of G4 to G7 bound by SHA-256 to protocol, config, plan, manifest and tooling,
  and a hard rule that the tool never reports "passed" or opens execution. `research_manifest` derives the filtered train and
  validation lists and `training/tr03/tr03.py research-plan` the exact exposure plan, only from complete valid ledgers.
- Protocol revised as asked: the wrong "Holm" wording is withdrawn; Bonferroni one-sided 97.5% bounds within an efficacy family and
  a safety family on a joint paired cluster bootstrap; the +10 pp target and +2 pp noninferiority margin kept; H2 recall as
  secondary; H3 against both comparators; S1 and S3 policies; absolute rates and D14 thresholds descriptive; cluster minima and
  precision limits; earlier per-origin gates kept with the Turkish frame gate as an addition; sample frozen, dropped templates not
  replaced; economic-schema track proposed; C2 optional; arm R withdrawn (config marks it so, plan regenerated).
- Added a human review guide with real examples outside the sample (a test checks that) and per-source rights options.
- Worklists gained columns (second-review and adjudication judgements, dates, workload batches); the selected rows are unchanged.
  A first test run found my own mistakes (a regenerated ledger hash key with a stray suffix, tests that mutated identity columns) and
  they were fixed; no check was weakened.
- Still not done: no ledger, roster or decision exists; no model, driver, training, generation or scoring; no sealed-test access.

## 2026-11-28: EXP-TR04 automated exploratory preparation (separate from EXP-TR03; no training)

- Task: after the technical lead accepted the gate-hardening preparation at `150992f`, prepare a separate automated exploratory
  experiment: audit the corpus automatically, exclude uncertain rights and incorrect labels, build a separate synthetic held-out
  benchmark, implement the executable driver on the TR02 infrastructure, freeze a one-epoch configuration and return for
  clearance. TR03 is frozen and unedited; its human gates are untouched.
- Rights: found that the EXP-TR02 licence addendum covers only the 93 İzmir packages of the probe and smoke subsets; the corpus
  uses 168. Fetched every package's CKAN record through `resource_show` (first attempt timed out in the foreground and finished in
  the background), kept text fields only and screened them with a pattern list. The strict rule (exclude anything uncertain) removes
  every World Bank, Eurostat and SRC-O03 to O05 layout and all external rows: all kept rows are İzmir layouts. This is a real cost
  and is stated in the protocol, not worked around.
- Labels: wrote cue lists for the 122 templates. The first pass flagged 15 lineages; all were lexicon false positives and the lists
  were narrowed, no template was relabelled. The row re-derivation found 25 duplicate rows and 12 rows whose ambiguous mention is
  also an exact column name (excluded). Fault injection needed fixes in my own mutation code (a `KeyError` from a missing field, a
  self-replacement that did not change the mention, a `StopIteration`); the audit now fails closed on records it cannot read.
- Held-out: wrote 55 phrasings with fictional layouts; the first generator run failed on two phrasings (one cue matched inside a
  Turkish word, one capital `I` lost by Turkish lower-casing), reworded; a docstring and a limitation string still said 31 lineages
  (55 is right) and were corrected before freezing.
- Driver: `training/tr04/` imports TR02 unchanged and adds its config, rules and reload. 90 new tests, no weights loaded.
- Not done, by design: no model loaded, nothing trained, generated or scored, no sealed-test access, no merge.

## 2026-11-28: EXP-TR04 single authorized exploratory run (execution at `374ae52`; evidence committed; no scoring)

- Authority: the technical lead's conditional clearance on PR #16 (comment 7243859598) and the owner's own interactive permission on
  their Mac (decision card tap at 18:32:45Z; "Go" at 19:43:04Z after the charger was connected; the first attempt stopped on the
  AC-power precondition and created nothing). A GitHub comment alone was not treated as the owner's approval.
- Run: commands were executed on the owner's Mac by a Remote Control session at the frozen commit; train then fresh reload, both
  complete, no stop rule fired. Numbers and limitations are in `docs/evidence/experiments/EXP-TR04-exploratory-lora/RESULT.md`;
  the run reports no quality, and no generation, scoring or held-out evaluation was run.
- Deviations recorded, not hidden: the external watcher had to be replaced about 25 s after launch (two bugs found in it),
  two of its branches are untested, and a broad path scan matched the literal `/etc/passwd` inside two synthetic refusal requests.
- Evidence commit: the auto-mode permission check on the Mac refused the first `git add`/commit/push attempts, and refused again
  after a decision card on the project thread. It was not worked around. The owner then wrote an explicit authorization naming
  the 75 files and the PR #16 branch, and the Mac session committed and pushed once as a fast-forward.
- Review of the evidence: the 74 listed file hashes were recomputed (0 mismatches; 75 files on disk including the manifest) and the
  headline numbers were recomputed from the committed event files. This reads the device's own records; nothing here is
  independently verified by a human.
- Review corrections (technical review of `9a69363`): the watcher replacement began about 55 s after launch (the 25 s is the unwatched gap), and
  train and validation rows share generator logic and style but no templates, layouts or families; both are recorded in `RESULT.md` section 7. The first
  wording in this entry ("about 25 s after launch") is superseded by that section.

## 2026-11-28: EXP-TR04 held-out evaluation preparation (no execution)

- Task (technical lead, PR #16 comment 7245706776, confirmed by the owner's tap in the project thread): prepare, without running,
  a minimal evaluation runner, a frozen preparation record and an offline scoring command for S0, S1 and S2 on the 346 held-out
  rows. No training, model loading, generation or scoring of held-out data is authorized; the training authorization was consumed.
- Reused: EXP-009 decoding and in-process stop rules, the Guard layer, the frozen scorer and paired bootstrap, the TR02/TR04
  verification helpers and the TR04 reload-phase adapter loading. Added: `training/tr04/eval.py`, `eval_config.json`,
  `src/axbench_tr/tr04_eval.py`, `tr04_eval_watch.py`, 97 tests and `EVAL_PREPARATION.md`.
- Findings while building it: the repository has no EXP-010 inference measurement (**corrected below: EXP-010 did run, on draft PR #11,
  which is not on this branch**), so the budget rests on EXP-009; a first prompt-hygiene check flagged bare operation names ("inspect", "relate") that are vocabulary in the system turn,
  so it now compares the user turn and only full frame names; a gold-in-prompt check missed JSON-escaped quotes; and `ps` cut the
  command line at 80 columns without a terminal, which would have hidden the child from the survivor scan (fixed with `-ww` and a
  regression test with a long command line). None of the watchdog has run against the real child.
- Not done, by design: no model loaded, no adapter loaded, nothing generated, no held-out row scored, no clearance or approval
  marker created, no sealed-test access.

## 2026-11-28: EXP-TR04 held-out evaluation hardening (still no execution)

- Task (technical lead, PR #16 comment 7247176240 `TR04-EVAL-HARDEN-9138d44`, approved by the owner's tap "Hardening, then Mac
  preflight"): fix the evaluation preparation before anything runs. Nothing was generated, loaded, trained or scored.
- Fixed: the watchdog reported `probe_failed` for a child that had exited cleanly between its poll and its probe, scanned for
  survivors across all of the user's processes by substring, and trusted a monotonic clock only against its start; the in-process
  monitor did not enforce the resident-memory or MLX-peak limits the config named and took its baseline after the model was loaded;
  `generate` could be started directly with a generic clearance; `sequence` believed an exit code of 0; `score` believed
  `measurements.json` and the watchdog result and exited 0 when a requirement failed. Each now has a regression test (see
  `EVAL_PREPARATION.md` sections 4 to 5).
- **Correction of my own history:** the earlier entry, the evaluation record and claim C-TR-31 said EXP-010 "was never run". That
  is wrong. EXP-010 ran and was scored on the separate draft PR #11 (commits `edf49fa`, `d8d0782`, `3452c9a`; a different corpus and
  adapter; median request about 1,026 ms, MLX peak 3.88 GB, RSS 2.67 GB, 8 length caps), which was read only and not touched. This
  branch lacks it; the EXP-009 budget is kept as the conservative basis and nothing from EXP-010 is extrapolated to TR04.
- Frozen results and protocol are not edited. `eval_config.json` changed (new SHA-256 in the PR description) because the record is
  immutable once reviewed: a change is a new version (`axbench-tr.tr04-eval/0.2`).
