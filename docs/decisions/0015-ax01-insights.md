# ADR 0015: AX-01 Insights, an evidence-grounded interpretation layer

- Status: Proposed (awaiting technical review and owner approval)
- Date: 2026-11-29
- Issue / PR: Issue #23 (STUDIO-004); draft PR targeting `feat/studio-003-canonical-app` (PR #22), cut from its head `3f771864`
- Extends ADR 0014 (the planner contract, worker protocol and Guard integration are unchanged)

## Context

Results show correct numbers, but the person still has to work out what they say, what could explain them and
what they cannot say. The owner asked for a scientific and economic interpretation layer in the Results screen,
in Turkish and English, in which every number comes from the Core, observations are kept apart from hypotheses
and causal claims, and the existing TR04 AX-01 model is reused through a contract separate from the planner.
No training, benchmark or automated model inference is authorised. The TR04 adapter was trained only to emit
planner JSON and its task accuracy is unmeasured; it cannot be trusted to write correct prose or numbers.

## Decision

1. **The model never writes content.** An insight is assembled deterministically from the Core result. AX-01
   may only *select and order ids* from closed lists the application builds (non-core evidence ids, applicable
   hypothesis ids, supported follow-up ids). Every sentence comes from a versioned bilingual template over
   typed facts, or from a curated hypothesis/follow-up catalogue. A model answer cannot add a sentence, a number
   or an id; core facts (the headline numbers) are always shown whatever the model selects.
2. **Typed evidence facts** (`axiom.insight/1` `evidence`): each fact has an id, a kind, the exact Core values it
   states, a typed path into the result, the columns it concerns and whether it is core. Facts restate computed
   values or make transparent display comparisons of values already in the result (difference of two group
   means, a share of a count, the mean-versus-median gap in units of the interquartile range, the highest and
   lowest of a list). Nothing new is estimated. A value the Core marked undefined stays undefined in the text.
3. **Bilingual from one structure.** The same facts render to English and Turkish. Numbers are formatted by one
   module (counts as grouped integers, coefficients with three decimals, shares as percentages with one decimal,
   other statistics to five significant digits; Turkish decimal comma and thousands point). A test extracts
   every numeric token of every rendered sentence and requires it to be a display form of a value stored in the
   same fact.
4. **Observations, hypotheses, limitations, next steps are separate sections** with separate labels
   ("Computed", "Hypothesis, not a finding"). Hypotheses are conditional and offered only when their
   applicability rule holds for the actual result. Economic hypotheses additionally require *explicit context*
   from the person (a closed vocabulary of eight column meanings: output per capita, income, education,
   unemployment, investment, inflation, population or size, geographic region); column names alone are never used
   to assume a field, unit, period or place. No causal conclusion is written anywhere.
5. **Follow-ups are existing operations only.** Each suggested analysis is a valid plan for inspect, relate,
   compare or cluster that fills the Analysis form; it never runs, passes the normal Guard review and needs the
   person's confirmation. Anything unsupported (causal designs, regression) is shown as future research without
   a run control.
6. **A separate interpretation contract** (`axiom.insight.prompt/1`) with its own fixed system instruction, hash
   (`registry.json` `insight` block, repeated by no pack manifest), 160-token cap and answer schema
   (`axiom.insight.candidate/1`, exact keys, ids only). The shared worker protocol gains one optional,
   additive `generate` parameter, `purpose` (`planner` default, `insight`); the worker enforces the system
   instruction hash that belongs to the purpose, so the two contracts cannot be swapped. The planner prompt, hash,
   decoding and Guard path are untouched (a test pins the registry hash and the planner prompt).
7. **Strict validation, fail closed.** The answer is parsed with the router's strict JSON parser (no duplicate
   keys, floats, extra text, over-size) and checked for the exact key set, the version, and that every id is in
   its offered list, without repeats. Anything else, a timeout, a crash, a busy or absent model, or a cancel
   gives the deterministic document with an honest reason. Nothing is repaired or retried.
8. **What the model sees** (only when the person asks, or has switched on automatic asking): the evidence ids,
   kinds, column names and the aggregate Core values of that one result, and the candidate ids. Never rows,
   file paths, dataset identity, hashes or the Passport. The Settings text for AX-01 states this.
9. **Operations and priority.** `insight_get` (instant, deterministic, no model), `insight_generate` (model
   lane, cancellable), `insight_cancel`; the allow-list is identical in Python, Rust and TypeScript (test-enforced).
   A planner request cancels a running insight request before it is queued. The AX-01 selection is cached in
   memory per result, language and context.
10. **Identity.** An insight has its own hash (`insight_sha256`) over its content, separate from the result hash
    and the Passport; it records the result hash it explains, the template and catalogue versions and, when the
    model took part, the pack, adapter hash and prompt version. It is not part of the Passport and changes no
    result. Insights work for results opened from disk.
11. **Defaults.** Insights are shown by default (`insights_enabled`); asking AX-01 automatically is **off**
    (`insights_auto_model`); the "Refine with AX-01" button is the normal route and is disabled until the model
    is ready.

## Consequences

- The deterministic layer is useful without any model and is fully testable; the model's contribution is
  limited to prioritisation, so its unmeasured accuracy cannot corrupt a number or a claim.
- The curated catalogue is a maintenance surface: every hypothesis is text a person should review. It is
  versioned (`axiom.insight.catalogue/1`) and the templates have their own version.
- Whether AX-01's ordering is better than the deterministic default is **unmeasured**. No live inference was
  run for this task; automated tests use the labelled FAKE worker. A later evaluation would need a pre-registered
  protocol and separate authorisation.
- Hypothesis wording is English and Turkish prose written for this change and not reviewed by a native-speaking
  economist; it should be reviewed before any wider release.

## Alternatives considered

- *Let the model write the explanation.* Rejected: unmeasured accuracy, fabricated numbers, untestable prose, and
  the grounding requirement could only be checked after the fact.
- *Infer economic context from column names.* Rejected: names such as `gdp_per_capita` suggest a field but not a
  unit, period or place; the person says what a column means.
- *Store insights in the Passport.* Rejected: the Passport attests a computation; an interpretation is not part
  of it and its text can change between template versions.
