# FINAL-001 Q3: composition manifest (integration candidate, draft)

Issue #47, task Q3. Branch `claude/final-001-integration-candidate`, **fresh from the exact accepted T1 head
`3379e322fbe9935b6481c5d0b7b53c4eb3f3238b`**. Nothing was merged to `main`; no source branch, pull request or acceptance
record was modified. This is an **integration candidate for review**, not a release, and not accepted by anyone.

Gate record (Issue #47 comments, 2026-12-02): T1 accepted (PR #37 comment 7337979011); T7 accepted offline-only
(PR #46 comment 7337979767); T6 macOS Core success on the exact head (run 46741523131, job 143288832588, with Windows
143288833826 and Studio 46741522782), making the conditional preparation-only acceptance effective (PR #44 comment
7337995811). All source heads were re-read unchanged and unmerged before starting.

## 1. What was composed, exactly once, in this order

| Step | Source (exact head) | How | Result commit | Conflicts |
|---|---|---|---|---|
| 1 | T2 `e606b44be4f8` | fast-forward (original commits kept) | `e606b44` | none |
| 2 | T3 `0ac6fe03eb3d` | fast-forward (T3 contains T2) | `0ac6fe0` | none |
| 3 | T4 `749c0501646b` | merge commit | `6841a97` | evidence files only |
| 4 | T5 `9e5ea7fede9e` | merge commit | `774d70a` | `REFERENCES.md`, `INDEX.md`, evidence files |
| 5 | T6 `7093e07e7c35` | merge commit | `d83bb36` | `REFERENCES.md`, `docs/decisions/README.md`, `INDEX.md`, evidence files |
| 6 | T7 `78dd70937a6a` | merge commit | `a984c93` | `INDEX.md`, evidence files |
| 7 | T0 `7cc1fcf10e17` | merge commit | `b35c45a` | `service.py`, `guard.py`, evidence files |
| 8 | integration resolutions (below) | commits after the T0 merge | see `git log` | n/a |

Original commits, authorship and messages of every source branch are preserved in history (no cherry-pick, rebase or
squash). T0 was merged last so its single code conflict was resolved where both tickets' tests already run.

## 2. Conflicts and their resolutions

* **Evidence and register files** (`AI_CONTRIBUTIONS`, `CLAIMS`, `DEVELOPMENT_LOG`): append-only; both sides kept in ticket
  order, no row edited. `INDEX.md`: the one shared `int-001b/` row now lists T1, T2, T3 and T5 together; the T6
  `int-001c-0/` row and the T7 report row were added. `REFERENCES.md`: REF-079 (T4), REF-080 to REF-084 (T5), REF-085 to
  REF-087 (T6) all kept; the access-date header lists REF-085 to REF-087 additionally. `docs/decisions/README.md`: rows 0023
  (T4) and 0024 (T6) kept and the "next unused identifier" sentence now says 0025. No identifier collided.
* **`src/axiom_router/guard.py`**: both `__all__` entries (`MANUAL_ONLY_OPERATIONS` from T4, `PreviewIdentity` from T0).
* **`src/axiom_studio/service.py`** (the real conflict, T0 against T1/T4):
  * `Service._review` now takes `guard` first and keeps T1's keyword-only `route`, `pack`, `route_version`; all four call
    sites pass both (the model, rules, manual propose and manual edit routes).
  * T0 removed the service's own `_latest_view` (the Guard now owns preview currency through `pending_preview`); T4's
    cancel path in `op_confirm_run` still cleared it, which raised `AttributeError` (found by the composed run of
    T4's own test, reported by the service as `internal_error`). The two lines were removed; T4 still drops the view of
    a cancelled preview from `_views`.
* **Tests that pinned a single branch's state** (changed on purpose; each keeps its original check):
  * `tests/test_studio_preview_lifetime.py` (T0): its executor spy was passed as `Guard(executor=...)`, but the composed
    service passes its own cancellable `_execute`, so the spy was bypassed and six tests saw no execution. The spy now
    wraps `service_module.execute`, which `_execute` calls; the assertions are unchanged.
  * `tests/test_router_verdict.py` (T2): the pinned hashes of router files; `guard.py` and `__init__.py` legitimately differ
    after T0/T4. The T1 baseline hashes stay and the composed hashes are pinned beside them.
  * `tests/test_insights_verify.py` (T7): T4's `TEMPLATE_VERSION` `/2` moves `identity.template_version`, which is inside
    the hashed document, so all eight legacy hashes move. The T1 hashes stay; the `/2` hashes are pinned; and the test now
    proves that putting only the version string back to `/1` reproduces the original T1 hashes, i.e. nothing else in the
    eight legacy documents changed. This is the evidence for T4's "existing wording unchanged".

## 3. Measured on the composed head (local, locked environment)

* `uv run pytest`: **2224 passed, 4 skipped** (the 4 are macOS-only installer tests). This is a measurement of the composed
  tree, not a sum of the branches. First run before the resolutions: 25 failed, 2199 passed (the items above).
* `uv run ruff check .` and `uv run ruff format --check .`: clean.
* Frontend, Rust and native checks are not run locally; the exact-head CI result is recorded on the pull request.
* Engine identity (`code.package_files_sha256`) changes with T4's engine files, as planned; Q5 records the compatibility
  checks for old and new results and Passports.

## 4. Known limitations of this candidate

Everything the accepted tickets recorded stays: the three template gaps and tied/truncated cluster extremes (Q4 scope),
T7's verifier does not yet know `corr_matrix` or template `/2` beyond using the current version string (Q4), no runtime
wiring of T2/T3/T7, no model or runtime check, no expert or native-speaker review, T5 prerequisites open.
