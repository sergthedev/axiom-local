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

## 2026-11-29 — STUDIO-001: AXIOM Studio first slice (Issue #17)

- Branch `feat/studio-001-foundation` from `main` at `92f11e9`; `src/axiom` and `src/axiom_router` unchanged. No
  experimental branch touched; no model loaded; no training, benchmark or sealed data.
- Baseline on main: 706 tests passed. After the change: 767 passed (the added 61 are Studio service tests).
- Installed with owner approval (build time only): rustup/Rust 1.100.1 (Homebrew), npm packages, Cargo crates, all locked.
- Built: Python service and CSV probe, Tauri shell, React interface, intro, EN/TR, tests, evidence script.
- Findings during testing: a double-click race in `runPlan` (the second call could pass before React re-rendered)
  was found by a unit test and fixed with a synchronous lock; a default Compare grouping on an identifier column
  (150 groups) led to distinct-count display and a smarter default; vitest accidentally started the development
  bridge (fixed by excluding the test mode); Vite 8 refuses a second dev server per project without `--bypass-lock`.
- macOS screen-capture and accessibility permission were not available, so the Tauri window was launched
  (`tauri dev`) and the sidecar round trip tested, but not screenshotted; screenshots are from headless Chrome.
- Limitations: development launch only; no packaging or Windows runtime; one machine.

## 2026-11-29 — STUDIO-001-R1: visual redesign after owner rejection (PR #18)

- Input: comment 7255191640 (visual lock). Branch head before the change: `9d6f86c`. `src/axiom`, `src/axiom_router` unchanged; no experiment, model or training work.
- Replaced the wrong first-pass mark and intro polygons with the recovered paths via one master SVG; added the brand asset generator, flat and titanium variants, `.icns`/`.ico`; rebuilt the intro to the owner's timeline; reworked tokens, shell and every screen.
- Added tests: exact geometry in every SVG and in the rendered Mark and intro, no copies of path data in sources, one-shot intro, timer and listener cleanup, reduced motion. Updated existing tests only where visible copy changed.
- Defect found: `studio/src/lib/` was ignored by the root `.gitignore` rule `lib/` and had never been committed, so PR #18's first head could not be built from a clean clone (CI only runs the Python suite, so it stayed green). Fixed in `studio/.gitignore`; verified with a clean export build.
- Evidence: after screenshots at four viewport sizes, seven intro frames, a launch recording and logo sheets; baseline 1280x800 set captured from a clean export of `9d6f86c` (with the missing helper file supplied for the capture only).
- Limits: no Tauri-window capture; presentation (finish, wordmark font, timing) is proposed and awaits the owner's visual review.

## 2026-11-29 - STUDIO-002 (Issue #19): smooth intro, standalone app, live AX-01

- Input: Issue #19 and the owner's authorisation; baseline PR #18 head `9739675` (unchanged). Branch `feat/studio-002-integration`. `src/axiom` and `src/axiom_router` unchanged; no training, no held-out or sealed data, no benchmark, no scoring.
- A: added a rAF frame probe and native measurement script; measured the legacy intro natively (about 3 fps); rebuilt the intro with compositor-only animation, deferred workspace mount and font warm-up; re-measured the packaged app (120-121 frames, p95 19 ms, no gap above 50 ms). Pinned the npm Tauri packages to the crate's minor version (a mismatch blocked `tauri build`).
- B: `src/axiom_studio/ax01` (registry, pack verification, supervised worker, resource policy, provider), service operations on a separate lane, Guard request-context flow with source `model`, UI states and EN/TR strings, 62 fake-worker tests. Assembled a local pack from the existing files (hashes matched the frozen record) and ran one bounded live session (one load, eight synthetic requests, none confirmed).
- C: relocatable Core runtime tooling (Homebrew CPython copied and relocated, locked packages with hashes, wheel without research code), Tauri bundle configuration, packaged launch (debug-only dev path), service log, `build_app.py`; verified signing, architecture, moved-copy launch, orphan cleanup, missing-runtime behaviour and identical result hash.
- D: storage schema and migration, versioned capabilities, `studio-tests` workflow (frontend and Rust), ADR 0014, build and update guide.
- Defect found and fixed: the first runtime build wrote packages into the Homebrew Python's site-packages; removed and verified; the script now uses `--target`.
- Limits: ad-hoc signing only; no native-window recording; Windows not addressed; adapter accuracy unmeasured.

## 2026-11-29 - STUDIO-002 intro-only hotfix (PR #20)

- Input: the owner's rejection of the reconstructed intro and the hotfix specification (PR #20 comment 7256547424). Scope: intro and its assets only; `src/`, AX-01, Core, Guard, storage and other UI untouched; no model load, inference, training or benchmark.
- Saved the approved reference unchanged (`docs/studio/intro-reference.html`); wrote the deterministic frame renderer, the encoder/verifier and `build_intro.py` (`studio/intro-source`); rendered 204 frames at 2880x1440, encoded 60 fps H.264 (8.8 MB), verified decoded frames at about 50 dB.
- Found and fixed a colour-tag defect (709 transfer lifted blacks) and a native start-up stall when loading through the `tauri://` scheme (blob preload).
- Replaced the dab-based intro component, CSS and path helper with a video player (skip, reduced motion, watchdogs, final-still fallback); rewrote the intro tests; added video playback probes to the measurement tooling; window background and CSP adjusted for the video.
- Native checks on the packaged app (8 launches, a moved copy through LaunchServices, corrupt and truncated video builds); evidence in `docs/evidence/studio-002/intro-hotfix`.
- Limits: no native recording; reduced motion and skip not exercised in the native window; visual approval pending.

## 2026-11-29 - STUDIO-003 (Issue #21): Settings repair, automatic AX-01 readiness, one canonical app

- Input: Issue #21 and the owner's authorisation; baseline PR #20 head `49a3492`; branch `feat/studio-003-canonical-app`. `src/axiom` and `src/axiom_router` unchanged; intro asset untouched (hash checked at build); no training, benchmark or model generation.
- Added a native self-test harness (env-gated) because UI scripting is not permitted; reproduced the Settings failure in the packaged app (`TypeError: commit.slice`), fixed it with defensive field readers, a screen error boundary and 19 tests; verified natively.
- AX-01: persisted `ax01_autoload` (default on), one automatic load per launch after intro + Core handshake, provider readiness evidence and worker liveness, Settings toggle and verification list (EN/TR), build record in About; recognized/installed the TR04 pack in the real store (data backed up first).
- Installation: `install_app.py` (check, archive, stage, swap, verify, restore), `install_model_pack.py`, `inventory_apps.py`; installed `/Applications/AXIOM Studio.app`; tested the installed app Finder-style on the real store (two fresh launches) and on isolated stores (persistence, damaged pack, full Core flow).
- Defects found and fixed on the way: the harness's Turkish "Açık" collision (test code), the installer staging inside `/Applications` leaving stale Launch Services entries (unregistered; script fixed).
- Open: owner's approval of the clean-up plan; Cmd+, and command palette natively unverified; Dock not touched.

## 2026-11-29 - STUDIO-004 (Issue #23): AX-01 Insights

- Input: Issue #23 and the owner's authorisation; baseline PR #22 head `3f77186`; branch `feat/studio-004-insights`. `src/axiom` and `src/axiom_router` unchanged; intro asset untouched; no training, benchmark or model generation.
- Designed the layer so the (unmeasured) model cannot corrupt a number or claim: typed evidence facts from the Core result, versioned bilingual templates, a curated conditional hypothesis and follow-up catalogue, and a separate model contract in which AX-01 only selects ids from closed lists (ADR 0015). Economic hypotheses need explicit person-given context from a closed vocabulary; names alone assume nothing.
- Implemented `src/axiom_studio/insights/` and `insights_service.py`, an additive worker `purpose` parameter (planner path and prompt hash untouched), `insight_get/generate/cancel`, planner-priority preemption, settings (`insights_enabled` default on, `insights_auto_model` default off), the Results-screen panel (EN/TR, language switch, context, evidence disclosure, copy, follow-up prefill) and a native self-test step.
- Tests: 66 new Python tests (all four operations, number grounding, edge cases, catalogue, strict candidate validation, injection, FAKE-worker fallbacks, cancel, priority, hash and Passport invariance, saved results, real worker purpose enforcement in a child process) and 11 frontend tests. Staged app built outside `/Applications` and self-tested natively on a throwaway home.
- Defects found on the way: a removed template variable (`trunc`) caught by the grounding test; an "off" selector in an existing frontend test that became ambiguous once Settings had more on/off groups (test code); a state-in-effect lint error in the panel (restructured to derived state).
- Not done by design: no live model request; the installed app was not replaced (the owner's running app was not touched); duplicate-app clean-up is still unapproved.
- Open: review of the catalogue and Turkish prose by a domain expert; evaluation of whether AX-01's selection helps (needs a pre-registered protocol and separate authorisation).
- 2026-11-29, owner-approved installation of the STUDIO-004 build to the canonical app (installation and verification only): see [studio-004/INSTALLATION.md](studio-004/INSTALLATION.md). User data and model pack unchanged; rollback archives recorded; no model generation.

## 2026-11-29/30 - STUDIO-005 (Issue #25): product excellence pass

- Input: Issue #25 and the owner's authorisation; base `05bb3e2` (head of `feat/studio-004-insights`); branch `feat/studio-005-product-excellence`. `src/axiom` and `src/axiom_router` unchanged; intro asset untouched; no training, benchmark or adapter change.
- Before any code change: native walkthrough of the installed 0.2.0 app with public World Bank and Eurostat data for Türkiye (throwaway HOME, cloned model pack), 25 window captures, UX audit U01-U23, model requests 1-3 of 6 logged in a predeclared ledger.
- Researched Positron, jamovi, JASP, Tableau, Apple Numbers and Observable Plot from public documentation; chose 11 low-risk items, sent 6 to the backlog and rejected 2 (collapsing limitations; a regression line).
- Implemented the chosen items in the React interface only, with 16 new frontend tests and a pytest that keeps the reason catalogue equal to the router contract. Built a staged app outside `/Applications` and used it again natively (17 after-captures, model requests 4-5; reserve unused).
- Defects found on the way: the macOS file panel ignored pid-posted keys (harness switched to HID events guarded by a frontmost check); one capture included the file panel and was deleted at once (the capture script now refuses while a panel is open); a `null` mock for `insight_get` crashed a new test (test code); the cluster count typed in the before-run did not land, so that run used k=3 (recorded).
- A second copy of the app with a loaded model triggered the AX-01 resource guard on this 16 GB Mac during the before-run; the guard worked as designed and the owner was told how to reload the model in their copy.
- Open: technical review; native-speaker review of the Turkish texts; backlog items in [studio-005/README.md](studio-005/README.md).

## 2026-11-30 - STUDIO-005 R1 (Issue #25, PR #26): scientific display correctness and five workflow improvements

- Input: the owner-approved R1 instructions on PR #26 (comment 7281681102); base `c7777ad`. `src/axiom` and `src/axiom_router` unchanged; intro asset untouched; no training, benchmark, adapter change or model request (ledger stays 5 of 6).
- Fixed the histogram range defect at the source (actual finite extrema beside the bins, constant column handled, legacy payload labelled) and implemented the five approved items as read-only projections with additive operations only: cluster membership (U19), missing-data preview bound to the Guard preview server-side (U21), reopening the matching file with a raw and logical SHA-256 check (U18), log10 display axes (U20), typographic minus (U23). ADR 0016.
- Also: Core warnings in the interface language (whitelist), returning-user Inspector, request-scoped AX-01 activity, Insights outcome that follows the language, Insights hierarchy, reduced-motion scrolling.
- Tests: pytest 918 to 965, vitest 116 to 144, cargo 15; protected identities compared with a direct Core run for all four operations including Passport replay.
- Defects found on the way (all fixed): the saved-result notice ran two sentences together; a plot stayed on screen after its dataset was closed; the membership search was not Turkish-aware (`AGRI` did not find `Ağrı`); information notices piled up; membership footnotes lacked a space; the scale control stretched across the card; the chart cropped a right-hand tick label. My own test-harness mistakes (a stray press of a close button; a file that already had CRLF line endings, so it was byte-identical to the original) were recorded, not hidden.
- Open: technical review; native-speaker review of the Turkish strings; the remaining issues listed in [studio-005/R1_REPORT.md](studio-005/R1_REPORT.md).

## 2026-11-30 - INT-001A (Issues #27, #28): architecture and failure analysis, research only

- Input: Issues #27 and #28 and the owner's request; read-only snapshot at PR #26 head `1a7c3fee`. Output: a documentation-only draft PR targeting the PR #26 branch (never `main`). No training, inference, benchmark, held-out access, download, application installation, dependency or runtime change; PR #26, the protected branches and every held-out file untouched; the held-out file was never opened.
- Read the repository evidence (ADRs 0004 to 0016, DR-003 to DR-005, EXP-009/010/013, TR04 records, STUDIO-005 evidence and code paths) and registered REF-042 to REF-078 with reading depth (`docs/research/intelligence-001/SOURCES.md`). Model, package and hardware metadata were read from public APIs into `SOURCE_SNAPSHOT.json` (no weights).
- Findings: the installed adapter's accuracy is unmeasured and earlier figures belong to other systems; the five live failures trace to identifiable components; infeasible slots and explicit parameters are decidable without a model; the Insights task was never trained for. Proposed: a staged hybrid, Core+ methods with independent oracles, an independent human-authored evaluation, release gates, and tickets T0 to T7 with decisions D-1 to D-11. ADRs 0017 to 0020 are Proposed.
- Discrepancies recorded, none fixed: ADR numbering collision between TR and Studio branches; `_latest_view` consistency with the Guard (by reading); AGENTS.md scope lock versus forecasting and retrieval. R1 CI re-read on 2026-11-30: all three check runs for head `1a7c3fee` completed with success; a local run on that head gave 961 passed, 4 skipped, ruff clean.
- Limits: no host reached for some sources from the container (Apple page read through the device browser pane); mlx-lm support for newer architectures not verified (ticket T5); methods papers are bibliographic records only; every number beyond cited figures is arithmetic or a proposal.
- Open: technical review; owner decisions D-1 to D-11; no implementation ticket opened.

## 2026-11-30 - INT-001B T1 (Issue #31): diagnostic provenance and architecture governance

- Input: Issue #31 and the Technical Lead clearance (comment 7289226944). Branch stacked on the exact PR #29 head `15d31fcb2be4843eacaabf177208c2fccbe3e7e4`; draft PR targeting that PR's branch; T0 (PR #36) not merged, cherry-picked or rebased. No model load or generation, training, benchmark or timing run, validation, held-out or sealed access, human data collection, download, network in the runtime, installation or merge.
- Done (governance, documentation only): ADR 0017 to 0020 acceptance records; ADR 0021 and 0022 reserved with a provenance map verified over all branch and pull-request heads; scope-lock amendment (method-card lookup, correlation matrix under review; RAG, retrieval, forecasting still excluded); stacked-draft-branch exception; T4 dependency wording reconciled (direct `scipy` pin belongs to T4); ledger template; governance status table.
- Done (code): additive `axiom.diagnostic/1` for planner and Insights replies, closed allow-lists checked against the source, bilingual reasons, route and pack identity where known, bounded in-memory counts, interface line; 46 Python tests (FAKE worker, synthetic fixtures), 5 frontend tests, 5 governance guard tests (34 more diagnostics tests in the review revision).
- Measured (local): baseline 961 passed, 4 skipped and vitest 144 passed before; after: 1012 passed, 4 skipped (1046 after the review revision), vitest 149 passed, ruff, `tsc` and eslint clean. CI on macOS and Windows is recorded on the pull request.
- Found: the recorded identity field is `code.package_files_sha256`, not `engine_sha256` as ADR 0019 and the roadmap prose said (corrected in the acceptance record and the roadmap cell). My first edit of ADR 0019 matched the wrong occurrence of a heading and removed text; the new governance guard test caught it before commit and the file was restored and edited again.
- Deferred: sanitized export of the counts (needs a new protocol operation or an `export_artifact` extension, which no existing contract supports). Not started: T2, T3, T4, T6 (Issues #32 to #35 are open, approved in principle and blocked at their start gates).
- Open: technical review of T1; the T2 and T3 start gates wait for the T0 and T1 reviews.
- Review revision (Technical Lead, PR #37 comment 7289918997): wording for `model_unavailable` and `model_busy` made truthful per sub-code; provider states reconciled with `provider.STATES` (three were missing); `re.match` replaced by `fullmatch` after a test showed a trailing newline was accepted; ticket status text corrected (T2 #32, T3 #33, T4 #34, T6 #35 open and blocked; T5 and T7 not authorized). Tests written first (9 of 34 failed), then fixed; 1046 passed, 4 skipped; vitest 149. No runtime semantics changed.

## 2026-11-30/12-01 - INT-001B T2 (Issue #32): deterministic understanding and independent verifier v0, shadow only

- Input: Issue #32 and the Technical Lead clearance (comment 7292658992; T1 accepted conditionally, T1 Studio CI deferred until before integration). Branch created from the exact T1 head `3379e322fbe9935b6481c5d0b7b53c4eb3f3238b` after checking the remote parent and a clean tree; draft PR targeting PR #37's branch. PR #36 and #37 not modified; nothing merged, rebased, cherry-picked or force-pushed. No model load or generation, training, benchmark or timing run, validation, held-out or sealed access, human data collection, download, network, installation or merge.
- Done: `src/axiom_router/understand.py` (`axiom.request/1`: bounded typed inputs, Unicode Turkish/English normalization with original-text spans, exact / confirmed-alias / small-lexicon linking with suggestions that never decide, explicit cluster `k` and named method extraction, ranges, bounds, conflicts and negation, refusal cues, feasibility, a fail-closed clear gate and a shadow proposal) and `src/axiom_router/verdict.py` (`axiom.verdict/1`: nine closed checks as pure functions, pass / fail / insufficient evidence, no repair, no confidence; a pure shadow harness, also next to the unchanged Rules v0.1). 183 tests on synthetic fixtures (137 unit and regression, 27 verifier and boundary, 19 seeded property tests).
- Measured (local): baseline 1046 passed, 4 skipped at the T1 head; after T2 1229 passed, 4 skipped (+183); ruff check and format clean; line-ending check clean. No frontend or Rust file changed. CI on macOS and Windows is recorded on the pull request. Report: [int-001b/T2_UNDERSTANDING.md](int-001b/T2_UNDERSTANDING.md).
- Found: a property test showed "for 1990, cluster ..." read as k = 1990 (a number before the verb "cluster" across a comma); count phrases now stop at punctuation. A first rule made every mention of a column whose name contains a refusal word (`province_code`) not clear; narrowed to instruction-override phrases, `k` forms and method names inside a name.
- Deviations from the INT-001A sketch, for review: a fifth verdict outcome `insufficient_evidence`; `partial` and `alias_suggested` link kinds; extra reading fields (`proposal`, `cues`, `negations`, `other_numbers`, `slots`, `tables_version`, `format_characters`).
- Open: technical review of T2. T3 (Issue #33) not started. The clear gate's precision is unmeasured and needs the independent evaluation.
- Review revision (Technical Lead, PR #38 comment 7293435731): accepted for shadow-only v0 the `insufficient_evidence` outcome, the additive fields and suggestion-only link kinds, `language_consistent` not applicable, global negation and non-deciding suffix matches (recorded in the T2 report, ADRs not rewritten). Three blocking corrections, tests written first (`tests/test_router_t2_revision.py`, 75 of 85 failed on `c9c92bd`): a sign before a count is now `invalid` (36 of 48 signed cases had been read as k = 4 with a clear plan); count phrases stop at punctuation; two verifier checks added (`reading_admissible`, so a blocked reading is never `consistent`; `clarification_supported`, so a clarification's reason and column ids are checked against the reading). No table, morphology, contract, route or dependency change.
- Second review revision (Technical Lead, PR #38 comment 7293665324), tests written first (`tests/test_router_t2_revision2.py`, 110 of 143 failed on `9ce1c9a`): a sign separated from the count by a line break or a Unicode space is now seen (96 of 120 such cases had been read as k = 4 with a clear plan), ranges and unrelated years unchanged; `clarification_supported` now fails a `missing_cluster_count` or `missing_correlation_method` clarification when the reading or the hint establishes another operation and returns `insufficient_evidence` when the operation is unresolved (it had been `not_applicable`, so these were `consistent`); recorded request #3 stays a discrepancy; the mention-cap test asserts the cap triggers. 1457 passed, 4 skipped; ruff clean. No contract, route, wiring or dependency change.

## 2026-12-01 - INT-001B T3 (Issue #33): schema-conditioned output constraint, offline automaton and mock token mask

- Input: Issue #33 and the Technical Lead clearance (comment 7302004528; T3 only), after the T2 acceptance for shadow-only scope (PR #38 comment 7301985631). Branch created from the exact T2 head `e606b44be4f8a9be5e363df36ae5b63cbc5f5ac6` after checking PR #38 (open, draft, unmerged, same head) and a clean tree; draft PR targeting PR #38's branch. PR #36, #37 and #38 not modified; nothing merged, rebased, cherry-picked or force-pushed. No model load, download or generation, no tokenizer, weights or pack read, no training, benchmark or timing run, no validation, held-out or sealed access, no human data collection, network, installation, new dependency or merge.
- Done: `src/axiom_router/constrain.py` (`axiom.candidate-grammar/0.1`): a deterministic, bounded character/byte automaton over the canonical subset of `axiom.candidate/1` (the `candidate_to_json` form), conditioned on the schema projection, the limits and the T2 reading; abstention always available; plans only when feasible, without a refusal cue, without any failing verifier check and with stated `k` and method enforced (unclear or negated parameters remove the plan); a token-mask interface over caller-supplied vocabularies with exact end-of-sequence handling. Not exported, not imported by any existing module, not wired. 168 tests on invented fixtures.
- Measured (local): baseline 1457 passed, 4 skipped at `e606b44`; after T3 1625 passed, 4 skipped (+168); ruff check and format clean; line-ending check clean. Exhaustive equality with an independent oracle on 45 fixtures (39,902 accepted strings). CI on macOS and Windows is recorded on the pull request. Report: [int-001b/T3_CONSTRAINT.md](int-001b/T3_CONSTRAINT.md).
- Found: a mutation of the second slot's required-column check survived the first fixture set (every fixture with named columns restricted the slot anyway); a fixture with one decided and one unresolved mention was added and catches it. A mutation of the `k` range check survived until a default-limits test (`k` = 1 with `max_k` 64) was added. Disabling the T2 feasibility gate changes no test because the slot sets imply it; it stays as defence in depth and a test checks they agree.
- Deviation from the T3 ticket text, for review: mask-build time was not measured (Issue #33 forbids timing benchmarks); state, step and trie-edge counts are reported instead.
- Open: technical review of T3 and its four review questions (blocked readings, clarifications contradicting facts, canonical subset only, ADR addendum). T4, T6 and later work not started. The T1 Studio exact-head CI debt is unchanged.
- Review revision (Technical Lead, PR #39 comment 7302591700): decisions recorded in the T3 report section 10 and a dated note on ADR 0018 (canonical ASCII subset accepted; clarification filtering deferred; timing deferred, not passed; the mock mask is not claimed resource-safe). Tests written first (`tests/test_router_t3_revision.py`, 21 of 22 failed on `6dd324f`, where 8 of 10 blocked readings still admitted a plan): a reading with any `READING_BLOCKERS` code (the verifier's own set) now admits no plan, with the closed exclusion `reading_blocked` after `refusal_cue`; CLARIFY, REJECT and end of sequence unchanged; ordinary missing or unresolved facts still admit plans. `candidate_invalid` was reached naturally (all-columns Inspect on a schema with a name collision). No T2, contract, runtime or dependency change.

## 2026-12-01 - INT-001B T4 (Issue #34): correlation matrix (`relate.corr_matrix`)

- Input: Issue #34 and the Technical Lead start authorization (comment 7292660135). Branch reset to the exact T1 head `3379e322fbe9935b6481c5d0b7b53c4eb3f3238b`; draft PR targeting the T1 branch. T2/T3 not used; T6 not started. No model, training, download, benchmark, timing, held-out, sealed or human data.
- Order: EXP-014 criteria and fixture families frozen and committed first (`3910335`); implementation and development tests committed (`941b244`); confirmation test written afterwards; first recorded run 8 of 8 passed, worst absolute error 8.9e-15 against 1e-12 (the test is collected by ordinary `pytest` and CI, so later runs repeat it as a regression).
- Baseline before the change: 1046 passed, 4 skipped (pytest), 149 passed (vitest). Final counts are on the pull request.
- Done: plan tag, result block, kernel reuse, caps, cancellation, Passport schema and checks, agreement rules, manual-only Guard rule, eligibility preview, interface (heat-map table, pair table, Stop), deterministic-only Insights, method registry, EN/TR method cards (expert review pending), ADR 0023 with the engine-identity release note, direct `scipy` pin, REF-015 read in full, REF-079 added.
- Found and fixed during development (test code only): two garbled lines in the new test file; a tampering case that changed nothing; a wrong import path; a test that expected an ASCII minus where the interface prints U+2212. The one product change after reading a source: the eigenvalue diagnostic now reports `eigenvalue_not_converged` instead of raising (NumPy documents `LinAlgError`).
- Limits: one local Linux x86_64 environment; macOS and Windows only through CI; cargo tests not run locally; no timing.
- Open: technical review; expert review of the method card; the Guard-refusal deviation from roadmap 3.1 (ADR 0023 decision 4).

### 2026-12-01 - INT-001B T4 review revision (PR #41, Technical Lead comment 7317603349)

- Four narrow corrections, regressions first (the new tests were run against the unrevised source and failed, then passed): the builder starts with no method and no policy; undefined cells take precedence in the eigenvalue diagnostic; cancellation has final checkpoints and request-versus-completion semantics (service answer `{requested, active, supported}`, UI "Stop requested"); the Passport consistency check rejects impossible counts, contradictory reasons, a near-constant reason for Spearman and a tolerance below `p * 1e-12`.
- Evidence: the first confirmation output is preserved; "run once" is restated as "first recorded run" (the test also runs in ordinary pytest and CI as a regression); memory is stated analytically as `O(p*n + p^2)` plus `O(n)` temporaries; the cancellation boundary is stated; the engine digest on the new head is reported on the pull request.
- Not done, by scope: no new method, dependency, timing or model; T1, T2, T3 and the frozen branches untouched; integration with the T0 repair (PR #36) is left as a test to write when the branches meet.

## 2026-12-01 - INT-001B T5 (Issue #42): read-only runtime compatibility audit

- Scope: static inspection of the already installed `mlx` 0.32.4, `mlx-metal` 0.32.4 and `mlx-lm` 0.32.2 environment on the development Mac, plus public configuration metadata read as text. Evidence branch on the exact T1 head `3379e322`; T3 (`0ac6fe03`) consulted read-only. Report: `docs/evidence/int-001b/T5_RUNTIME_COMPATIBILITY.md`. Documentation only.
- Done: environment matches the pinned configuration (45 of 45 distributions equal `envs/model/uv.lock`; `RECORD` hashes match); `qwen3`, `qwen3_5`, `gemma4` and `gemma4_text` modules present; `stream_generate` forwards `logits_processors` and the processor contract (tokens include the prompt, logits `(1, V)`, stop ids as a set) recorded; seven gaps to the T3 mock mask listed; LoRA key selection is by module path and silent on non-matching keys, so the incumbent `q_proj`/`v_proj` convention matches 2 of 8 blocks on Qwen3.5 and only `q_proj` on Gemma 4 E2B (static reading only).
- Not done, by design: no import, load, generation, installation, download of a model asset, tokenizer read, training, timing or benchmark. Runtime compatibility of the candidates, tokenizer coverage, chat-template flags for Qwen3.5 and Gemma 4, the effective stop sets and 4-bit artifacts remain UNVERIFIED.
- Disclosure: the public `config.json` and `generation_config.json` files were fetched as small text files to session scratch (not committed); `REFERENCES.md` was not edited because the ticket limits changes to `docs/evidence/`.
- Review revision (Technical Lead, PR #43 comment 7319096469): absent `qwen3_5_text` module separated from the present `gemma4_text` module (M10, new M31); the observed environment qualified as the granted folder and its ARM64 wheel metadata, not a confirmed identity of the target Mac or Studio runtime; `RECORD` counts restated as hash-bearing in-package entries of three packages only (the other 42 distributions compared by name and version); the statement about 4-bit artifacts corrected (none inspected); all-masked or non-finite logits recorded as UNVERIFIED and a fail-closed prerequisite (new M32, P3); status words aligned (M28, M30); the consulted sources registered as REF-080 to REF-084 under the narrow exception the Technical Lead granted. No new source read or fetched; no runtime work.
- Open: technical review of the T5 revision and exact-head CI. T6 and T7 not started.
## 2026-12-01 - INT-001C-0 T6 (Issue #35): independent evaluation preparation (no collection or scoring)

- Input: Issue #35 and the Technical Lead start authorization (comment 7292661221). Base: exact T1 head `3379e32` (PR #37), checked on the remote with a clean tree; new branch and a separate draft PR targeting the T1 branch. T2 to T5 not used. No model load, generation, inference, training, benchmark or timing run, download, held-out, validation or sealed access, recruitment, consent or collection; installation limited to `uv sync --locked`.
- Done: draft consent text (EN, TR), author instructions, annotation and adjudication guide with a severity rubric, dataset card template with provenance and licence fields, sealed custody protocol, pre-registration template, pilot proposal (5 authors, 150 items as a proposal), owner decision sheet with permissions P-1 to P-7 (`docs/evaluation/`); `src/axeval` (standard library only) with grouped splits by connected components, leakage, agreement and interval tools and a CLI; ADR 0024 (Proposed); REF-085 to REF-087.
- Findings: the protocol's zero-S1 gate and 95 % precision gate conflict under its own S1 definition (two options for the owner); grouped splits are infeasible unless authors write in blocks with exclusive layouts; zero observed severe events only bound the rate (1.98 % at 150 items, 0.50 % at 600; worse with clustering); hashes do not provide custody, and folders granted to AI tools must hold no sealed file.
- Tests: 32 new tests on invented fixtures (oracles: scikit-learn, SciPy, Krippendorff's published examples, brute-force components, full Levenshtein). The first full local run and CI are recorded on the pull request.
- Numbering: REF-079 to REF-084 and ADR 0023 are used on the parallel T4 and T5 draft branches, so this branch uses REF-085 to REF-087 and ADR 0024; claims use the new prefix C-EVAL because C-INT numbers already collide between parallel branches.
- Open: technical review; owner decisions OD-1 to OD-14; native-speaker review of the Turkish drafts. T7 not started.
- Review revision (Technical Lead, PR #44 comment 7320290767; owner decision OD-6 option B, comment 7323449978): regression tests written first (25 of 29 failed on the first head), then fail-closed boundaries, closed error codes, strict JSON, typed set labels, split validation and "not found" versus "proven infeasible", and a degenerate-bootstrap flag; documents aligned (non-overlapping S1/S2 rubric as a dated interpretation of the protocol, cluster-aware G-F bound requirement, pilot versus full registration and permission order, custody incidents invalidate a freeze, `gold_unresolved` handling). First-head CI was green on macOS, Windows and Studio. No data, model, recruitment or T7 work.

## 2026-12-01 - INT-001E-0 T7 (Issue #45): deterministic claim verification for Insights facts and templates

- Input: Issue #45 and the Technical Lead start authorization (T7 only, Sonnet High, independent no-model task). Clean branch from the exact T1 head `3379e322fbe9935b6481c5d0b7b53c4eb3f3238b` (PR #37 branch, remote head verified before starting); T2 not consulted or integrated; PRs #36 to #44 untouched. The authorization asked that T6's implementation thread has stopped editing and waits only for CI; at the start PR #44 was still at head `7093e07e7c35aae1ed4932bc63bcb02c272c2897`, the head the authorization names, and the owner asked for T7 to run. No model load, import or generation, training, download, installation beyond `uv sync --locked`, benchmark or timing, human or real data, validation, held-out or sealed access, runtime wiring, merge or force-push.
- Done: pure verifier `src/axiom_studio/insights/verify.py` (seven supported predicates, three deferred, closed claim levels and hedges, typed evidence references, exact result identity, independent re-derivation from the Core result, 48 reason codes, three verdicts, document regression guard for the four operations in English and Turkish); invented fixtures; 207 tests; contract, predicate and fact-kind coverage, reason table, gaps and gates in `int-001b/T7_CLAIM_VERIFIER.md`.
- Order of work, stated plainly: fixtures and the golden hashes of the eight legacy documents were recorded on the unmodified T1 base first; the verifier draft then preceded the test file (a departure from strict tests-first); the test failures that followed were helper and module defects (duplicate claim ids and eagerly evaluated defaults in the helpers; evidence-kind checks running before the operation check; a malformed Core result raising `KeyError` instead of `EvidenceError`), fixed without relaxing any expectation. A per-value perturbation test then showed that the first version of the fact re-reading left many stored values unchecked (inertia, balance flags, shares, cluster means, asymmetry inputs and others); those checks were added, leaving only two display-only constants.
- Found (not repaired, recorded as gaps): the compare extremes sentence names one group when means tie; a correlation on fewer than 10 valid pairs has no small-n hedge in any template; the band note says "above 0.8" while exactly 0.8 is labelled very strong.
- Measured (local): 207 new tests pass; whole suite 1253 passed, 4 skipped; ruff check and format clean; 15 of 15 applied injected faults were caught by the tests (one-off, not stored).
- Not done / deferred: wiring into the service, `axiom.insight/2`, model-proposed-claim evaluation, interval, effect-size and diagnostic predicates (no evidence exists), template changes, expert and native-speaker review.
- Open: technical review of T7; CI on the exact pushed head.
- Review revision (Technical Lead, PR #46 comment 7326389414), tests first: regression tests committed before any change (153 failed, 243 passed on the reviewed head), then the verifier only was corrected for untrusted shapes and bounds, evidence-subject binding and display-name collisions, exact limitations, confirmed context and scope, and displayed-scope restatement of cluster extremes. Reasons grew from 48 to 57. Producers, templates, facts and the three recorded template gaps are untouched; tied and truncated cluster extremes were added as recorded gaps. Results and the measured counts are in `docs/evidence/int-001b/T7_CLAIM_VERIFIER.md` section 9; the exact-head CI is on the pull request.
## 2026-11-30 - Issue #30 (INT-001B T0): Guard preview lifetime consistency

- Input: owner-approved Issue #30, based on the pinned R1 head `1a7c3fe` of PR #26 (PR #29 not used as a base). Followed the INT-001A review's suspicion by running the code, not by reading it.
- Reproduced first: ten tests failed on the unmodified R1 head (counts for superseded, expired and failed-confirm previews, a request landing mid-projection); the other tests documented what already worked. `confirm_run` refused every stale token and the executor spy stayed at zero calls, so no bypass was found or claimed.
- Fix: a read-only `Guard.pending_preview` query and `Guard.ttl_seconds`; shared `_expired` and `_matches_current` helpers so `confirm` and the query cannot drift; the service pointer `_latest_view` and the literal 900 removed; the service re-asks the Guard after computing counts. Authorization policy, tokens, digest, TTL value, plans, results and the Passport unchanged.
- Tests: 27 lifetime tests, 4 Guard query tests; result hash equals a direct Core run for all four operations after stale traffic. The macOS installer tests skip on Linux.
- Environment note: building the locked test environment (`uv sync --locked`, git-ignored `.venv`) was refused by the automatic permission check and run only after the owner approved it on a decision card.
- Open: technical review; macOS and Windows CI; native app not exercised.

## 2026-12-02 - FINAL-001 Q3/Q4 (Issue #47): integration candidate and closing the recorded Insights gaps

- Q3: composed the exact accepted heads of T2, T3, T4, T5, T6, T7 and T0 on a fresh branch from T1 (manifest: `docs/evidence/final-001/COMPOSITION_MANIFEST.md`). One real code conflict (T0 against T1/T4 in `service.py`), three tests that pinned a single branch's state were adapted without weakening their checks.
- Q4 (tests first: 43 of 70 failed on the composed head): template version `/3` closes the three recorded template gaps and the cluster tie/scope gap, and the T7 verifier is reconciled with T4's `corr_matrix`. Old and new goldens are retained. Details in `docs/evidence/int-001b/T7_CLAIM_VERIFIER.md` section 10.
- Measured (local): whole suite 2295 passed, 4 skipped; ruff clean. Exact-head CI is recorded on the pull request.
- Not done: expert and native-language review of the new Turkish wording; runtime wiring; the T0/T2/T3 offline items of Q4 beyond what the accepted tickets already test (see the PR).

- Q4b: wrote the adapter tests first (red), then `src/axiom_router/constrain_adapter.py` (mock-only masked-logits processor over plain floats) and a composed cancellation test (matrix cancelled at the final checkpoints, T0 x T4). The T3 import-boundary pin was widened to name the adapter as its single importer and a new pin keeps anything else from importing the adapter. Status of T5 gaps G1 to G7 and prerequisites P1 to P8 is tracked in `docs/evidence/final-001/Q4_GAP_STATUS.md`.
- Measured (local): whole suite 2355 passed, 4 skipped; ruff clean. CI at `f234496` (Q4a): macOS Core, Windows Core and Studio all succeeded (jobs 143304983292, 143304983046, 143304982920).
- Not done: any real model, tokenizer or timing step; T5 G3, G5, G7 and prerequisites P1, P2, P4 (measurement), P5 to P7 stay open.

## 2026-12-02 - FINAL-001 Q5 (Issue #47): offline QA of the integration candidate

- Resumed after the owner lifted the emergency safe stop; verified the heads first: candidate `6bfe797` (CI green), `release/preview` `96847a1` with PR #50 (documentation only, not modified), `main` unchanged.
- Wrote `tests/test_final_qa.py` (33 tests on invented fixtures: Turkish characters, missingness, constants, ties, invalid headers, 20,000-row bounded case, Guard confirm/cancel/expiry, history, Passport tamper/replay/export, no-model fallback). No product regression was found; the first failures were wrong assumptions in the new tests (result shapes, API parameter names), fixed in the tests only.
- Measured (local, Linux container): 2388 passed, 4 skipped; ruff clean; frontend typecheck, lint, 158 tests and a vite build pass; intro video SHA-256 unchanged.
- Blocked: the staged Apple Silicon build and any native walkthrough (no macOS here; Rust crates not vendored). No artifact is claimed. See `docs/evidence/final-001/Q5_QA_REPORT.md`.
- Q5 CI finding: macOS Core on `fcef6fe` failed one of my new tests (job 143350825605). Root cause: the no-model test assumed the AX-01 state `unsupported`, true only on hosts that cannot run the pack; a supported macOS runner correctly reports `not_installed`. A test bug, fixed in the test only (`da015ac`); exact-head CI at `da015ac` is green on macOS Core (2392 passed), Windows Core (2271 passed, 121 skipped) and Studio.

## 2026-12-02 - FINAL-001 Q6 (Issue #47): repository preparation

- Verified the PR #50 documentation (head `96847a1`) against the implementation: capability claims, example commands (run on the synthetic example, replay `exact_match`), quick start, CI references and relative links (0 broken). The branch was not modified; an additive, checked patch (`docs/evidence/final-001/preview-reconciliation.patch`) updates only the verification section and the roadmap P10 row.
- Added the cleanup manifest (nothing tracked was deleted; two experiment `.log` files and all evidence preserved; no absolute paths or credential-shaped strings found), an unpublished release-notes draft and a handoff script that separates measured from not-established claims.
- Not done: any change to `release/preview`, `main` or the installed app; the staged build.
- 2026-12-02 FINAL-002 (Issue #47): audited the exact release candidate (PR #49 head `09d440f`, CI incl. one targeted rerun of a runner-cancelled Studio job), verified the AX-01 adapter and base identities against the frozen EXP-TR04 record, found and removed build-account paths from the distribution copy of the model pack, built the 3.4 GB pack ZIP, ran a bounded synthetic-data smoke test of the distributed artifacts in a throwaway profile (10 AX-01 requests: 6 correct, 4 clarifications; manual K-means and matrix; Passport replays exact), prepared Hugging Face repository contents, release notes, installation guide (English and Turkish) and this documentation branch. Nothing was uploaded, tagged, published or merged. Recorded incidents: an accidental launch of the app against the real profile for a few seconds (no request sent) and preference-file leakage from the file dialog; see `docs/evidence/final-002/README.md`.
