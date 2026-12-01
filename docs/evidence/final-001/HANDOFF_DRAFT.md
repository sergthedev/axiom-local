# FINAL-001 handoff draft (Q6/Q7, partial; drafted 2026-12-02)

**Status: truthful partial handoff. This is not a final product, not a release candidate and not an acceptance record.**
Composition (Q3), the offline gap closure (Q4) and the staged-build QA (Q5) have **not been started** because their gates
in Issue #47 are not met. Nothing here replaces a Technical Lead or owner decision.

## 1. Exact heads and checks (measured, 2026-12-01 to 12-02)

| PR | Role | Exact head | macOS Core | Windows Core | Studio | Gate state |
|---|---|---|---|---|---|---|
| #37 | T1 | `3379e322` | n/a here | n/a here | success after one rerun (run 46499919916, job 143034733717; earlier cancellations had no runner assigned) | conditional; Studio exact-head gate now met by CI, acceptance is the Technical Lead's |
| #44 | T6 | `7093e07e` | **cancelled twice, no runner assigned (not verified)** | success | success | HOLD |
| #46 | T7 | `78dd7093` | success (job 143026194803) | success (143026194357) | success (143026193890) | revision pushed, review pending |
| #48 | Q2 plan | `3f350707` | success | success | success | documentation only |

Other heads in the Issue #47 inventory were read and not changed.

## 2. Completed, blocked, skipped

* **Done:** Q0 (T7 revision, tests first: 153 failing tests committed before the fix, then 399 passing; whole suite 1445
  passed, 4 skipped; ruff clean). Q1 (diagnosis and one rerun each). Q2 (integration plan with a read-only conflict
  inventory).
* **Blocked:** T6 macOS Core on its exact head (runner starvation, no further rerun by rule); acceptance of T6 and T7.
* **Not started (gated):** Q3 composition, Q4 (T0/T2/T3 offline gaps, T7 producer fixes with a template version bump and
  old/new goldens), Q5 (staged native build and QA), a README rewrite for a candidate that does not exist yet.
* **Cleanup manifest:** nothing removed, nothing deleted, no branch, issue or PR touched. Disposable scratch files lived
  outside the repository.

## 3. Known limitations (carried forward, unchanged)

Three template gaps in the T1 producers (tied compare extremes, no relate small-n caution, inclusive 0.8 wording) plus
tied/truncated cluster extremes; "ten" is a provisional descriptive caution policy; no statistician or native-speaker
review; the T5 runtime gaps G1 to G7 and prerequisites P1 to P8; every figure about model accuracy remains unmeasured.

## 4. Rollback

Every source branch is unmodified; the only additions are this documentation branch and PR #46's revision commits.
Closing PR #48 removes the plan. The installed Studio, user data, the intro asset
(SHA-256 `3396a837640a223e2fd24eec88763aeb22aaaafa391ffbb8cb389742b8c29cf1`), the TR04 pack, adapter and runtime and the
frozen PRs #11/#13/#15/#16 were not touched.

## 5. Next authorizations needed

1. Technical Lead review of T7 (PR #46) and decision on T6 (macOS Core rerun or an approved equivalent).
2. Technical Lead acceptance of the T1 Studio result, which unlocks the Q3 composition on a fresh branch.
3. A decision on the template/fact changes and the descriptive caution policy before Q4's producer fixes.
4. Separate owner approval for any real-runtime check, release, merge to `main` or installation.
