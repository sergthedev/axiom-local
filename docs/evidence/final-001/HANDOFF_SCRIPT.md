# FINAL-001 handoff and presentation script

A short script for presenting the integration candidate honestly. Every statement is tagged **measured** (observed in
a recorded run), **implemented** (code and tests exist) or **not established**. Numbers come from `Q5_QA_REPORT.md`,
`Q4_GAP_STATUS.md` and the exact-head CI on PR #49.

1. **What AXIOM is.** A local, offline, deterministic workbench for descriptive statistics, correlation, group comparison
   and clustering. The engine calculates; a language model, when present, only proposes a plan that the person confirms.
   (implemented)
2. **What is new in this candidate.** A correlation matrix with an explicit method and missing-value policy, a heatmap and an
   accessible table, Passport and replay, and cancellation; a stricter one-shot preview; corrected Insight wording for ties
   and small samples. (implemented; tests on invented data)
3. **Show the safety path.** Load a synthetic CSV, review the schema, build a plan by hand, read the exact preview, confirm
   once, see the result, create a Passport, replay it in a fresh process. A second confirmation of the same preview is
   refused; an expired or cancelled preview does not run. (measured by the tests; demo on a Mac is not yet done)
4. **Show the honest failure states.** A constant column gives an undefined value, never zero; a null matrix cell states its
   reason; a bad header gives a named error. With no model installed the manual route and the deterministic Insights still work.
   (measured by the tests)
5. **What the checks say.** Python suite 2,388 passed and 4 skipped (macOS-only installer tests) on a Linux container;
   frontend 158 tests passed; the intro video hash is unchanged; CI per commit is on PR #49. (measured)
6. **What nobody has established.** Model accuracy, TR04 task performance, native Mac behavior, VoiceOver and keyboard use,
   the real heatmap in the app, Turkish wording quality, statistician review of the conventions (bands, the small-sample
   threshold), real tokenizer and runtime compatibility, performance. (not established)
7. **What is blocked.** The staged Apple Silicon build needs a Mac and the owner's go-ahead; none was produced, so there is
   no installer, checksum or install procedure yet. (blocked)
8. **Do not say** "production ready", "validated", "accurate model", "notarized", "released", or that any reviewer accepted
   the candidate.
