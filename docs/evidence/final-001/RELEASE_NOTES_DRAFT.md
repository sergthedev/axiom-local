# AXIOM development preview: release notes (DRAFT, not published)

**This is a draft for owner and Technical Lead review. Nothing has been released, tagged or published. No release
exists, and this text must not be used as one until the owner approves.**

Candidate: draft PR #49, branch `claude/final-001-integration-candidate`. The exact commit is named in the final
handoff on Issue #47.

## What the candidate adds over the earlier baseline

* **Correlation matrix** (manual route): Pearson or Spearman over chosen numeric columns, an explicit missing-value
  policy (pairwise or listwise), null cells with recorded reasons, a positive-semidefinite diagnostic, a heatmap with a fixed
  [-1, 1] scale, an accessible table, Passport and replay support, and cancellation of a running matrix.
* **Guard preview lifetime** (T0): the Guard owns the one-shot preview; stale, superseded, expired, cancelled or consumed
  previews get no counts and cannot run.
* **Insights**: template version `/3` states tied extremes with their true scope, adds a provisional small-sample caution
  for correlations, and keeps old and new goldens; a pure offline claim verifier checks the documents against the Core result.
* **Intelligence extensions, shadow or mock only**: deterministic intent reader and independent verdict checker (T2), schema-
  constrained output automaton and a mock-only masked-logits adapter (T3, Q4). None is wired into live generation.
* **Independent evaluation preparation** (T6): draft protocol, Turkish consent text, grouped split and leakage tooling.
  Preparation only; no human data collected and no system scored.
* **Static runtime compatibility audit** (T5): a written report; nothing was run.

## What it does not do

No model was loaded, trained or evaluated for this candidate. No claim of model accuracy, production readiness or
independent scientific validation is made. No forecasting, regression, p-values or causal inference. A packaged
Apple Silicon application was **not** built (see Q5 report), so there is no installer, checksum or installation procedure
to give yet.

## Verification (measured, with the limits)

Local Linux container: Python suite and ruff, frontend typecheck, lint, tests and build all pass (counts in
`Q5_QA_REPORT.md`). Exact-head CI results per commit are on PR #49. Statistical results use invented or synthetic data.
Native app behavior, VoiceOver and keyboard use, real heatmap rendering and Turkish wording quality are not reviewed.

## Known limitations

See `Q4_GAP_STATUS.md` (open runtime gates G3, G5, G7 and prerequisites P1, P2, P4 to P7), `Q5_QA_REPORT.md` and the
T7 evidence file (Bands, the small-sample threshold and the relate caution are conventions without statistician review).

## Install and rollback (once a build exists)

Not available yet. When the owner builds the app on an Apple Silicon Mac into a separate folder
(`studio/scripts/build_app.py --out <folder outside the repository>`), the existing installer keeps a backup of the
installed copy for rollback; user data and model assets are separate and untouched. Nothing here replaces the installed app.
