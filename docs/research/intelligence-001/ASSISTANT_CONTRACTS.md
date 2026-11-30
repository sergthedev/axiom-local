# INT-001A assistant contracts (proposal only)

Status: **design proposal. No runtime code, no schema in this file is implemented.** Contract names carry a version so
that the current protocols (`axiom.candidate/1`, `axiom.schema-view/1`, `axiom.prompt/1`, `axiom.plan/1`,
`axiom.insight/1`, `axiom.guard-policy/2`, `axiom.passport/1`) stay byte-for-byte as they are. Every new contract is
additive; a reader of an older contract never has to understand a newer one.

Vocabulary: **observed** (computed from the file), **confirmed** (stated by the person), **suggested** (proposed by code
or a model, not yet accepted), **computed** (produced by the Core).

## 1. Trust boundaries

```
UNTRUSTED (data, never instructions)             TYPED PARSERS                    TRUSTED
 request text, follow-up text         ─┐
 CSV bytes, headers, cell text        ─┼─▶ strict parse, size caps, ─────▶ Core (kernels, ingest, Passport)
 user-typed aliases and context text  ─┤    NFC normalization,              Guard (bind, preview, confirm)
 model output                         ─┤    closed vocabularies,            method registry, method cards,
 imported projects or saved results   ─┘    no repair                       insight catalogue, registry.json
```

Rules:

1. Nothing from the left reaches the right except through a typed parser that rejects rather than repairs.
2. Headers and aliases are displayed with `display_name` escaping (ADR 0009) and are never concatenated into an
   instruction. The model sees them inside a JSON data field, as today.
3. Method cards and the catalogue are static, versioned, human-authored files shipped with the application. They contain
   no user data. A model never writes to them.
4. The model's reach is the set of ids and values the application put in front of it. It cannot name a file, a hash, a
   path, a tool or an operation that is not in the offered closed list.
5. Authorization is created only by the person's confirmation of a Guard preview. No contract below carries an
   authorization field.

## 2. `axiom.context/1`: typed dataset context

Purpose: let the application know what columns *mean* without guessing, and keep the person's statements separate from
what the file shows.

```jsonc
{
  "version": "axiom.context/1",
  "dataset": { "raw_sha256": "…", "logical_sha256": "…", "schema_sha256": "…" },   // binds the context to one dataset
  "columns": [{
    "id": "c3",                                   // schema-local id, as axiom.schema-view/1
    "name": "cpi_inflation_pct",                  // exact header (untrusted text)
    "kind": "numeric",                            // observed, from the Core
    "profile": { "n": 35, "n_missing": 0, "min": 1.6, "max": 105.2, "distinct": 35 },  // bounded aggregates, observed
    "meaning":  { "value": "inflation", "status": "confirmed" },      // closed vocabulary, see below
    "unit":     { "value": "percent_per_year", "status": "confirmed" },// closed vocabulary or null
    "time_role":{ "value": null, "status": "observed" },              // none | period_label | period_index | frequency
    "aliases":  [{ "text": "enflasyon", "lang": "tr", "status": "confirmed" }],
    "geography":{ "value": null, "status": "observed" }
  }],
  "dataset_notes": { "frequency": {"value": "annual", "status": "suggested"}, "scope": null },
  "limits": { "max_columns": 64, "max_aliases_per_column": 8, "max_alias_chars": 64 }
}
```

- `meaning` extends the eight values of ADR 0015 (output per capita, income, education, unemployment, investment, inflation,
  population or size, geographic region) into a versioned closed vocabulary with stable ids and bilingual labels. Free
  text is allowed only in `aliases`, which are search keys, never instructions.
- `status` decides what may be used: only `confirmed` and `observed` fields can decide a link or unlock a hypothesis;
  `suggested` fields are shown as suggestions and change nothing until accepted.
- **What the model sees**: `id`, `name`, `kind`, confirmed `meaning`, confirmed `unit`, confirmed `time_role`. Not the
  profile, not aliases (the resolver uses them), not rows.
- Invalidation: any change of `dataset.*` discards the context and every pending request, as `Guard.set_dataset` does today.
- Persistence: a context may be saved next to a dataset by the person's explicit action, as the person's own annotation,
  never inside a Passport (a Passport attests a computation, not an interpretation; ADR 0015, alternative 3).

## 3. `axiom.request/1`: the deterministic reading

Output of the understanding layer. It is a *reading with evidence*, not a decision.

```jsonc
{
  "version": "axiom.request/1",
  "text_sha256": "…", "lang": "tr",                        // detected from script and stop words; mixed allowed
  "question_type": "relationship",                         // closed: summary, relationship, difference, grouping, missing, distribution, causal, forecast, test, other
  "operation_cues": [{ "op": "relate", "span": [31, 37], "strength": "strong" }],
  "mentions": [{
    "span": [0, 9], "text": "enflasyon",
    "links": [{ "column": "c3", "how": "alias_confirmed", "evidence": "alias:enflasyon" }]   // how: exact | alias_confirmed | lexicon | suffix | fuzzy1 | none
  }],
  "parameters": { "k": null, "method": null, "n_groups": null },        // only if stated; each with span and form ("4", "dört", "k=4")
  "refusal_cues": [],                                       // closed reason codes of axiom.candidate/1
  "feasibility": { "relate": true, "compare": false, "cluster": true, "inspect": true,
                   "why_not": { "compare": "no_text_column" } },
  "clear": false,                                           // all slots exact or confirmed, one operation, parameters explicit
  "missing": ["method"]                                     // what would make it clear
}
```

`clear` is a *gate*, defined as: exactly one operation cue; every required slot linked by `exact`, `alias_confirmed` or
`lexicon` with no competing link; every stated parameter present; the operation feasible; no refusal cue. Anything else
is `not clear` and the reason is in `missing`. The gate's precision is a release metric, not an assumption.

## 4. The candidate and verdict contracts

`axiom.candidate/1` is unchanged. Two additions are separate objects so that the model-facing contract does not grow:

```jsonc
// Verdict of the verifier on any candidate, from either route. Never produced by a model.
{ "version": "axiom.verdict/1",
  "route": "rules" | "model",
  "outcome": "consistent" | "discrepancy" | "infeasible" | "unsupported",
  "checks": [ { "id": "k_matches_request",  "result": "pass" },
              { "id": "kinds_feasible",     "result": "pass" },
              { "id": "named_columns_used", "result": "fail", "detail": {"mention": "c3", "unused": true} } ],
  "readings": [ /* one or two typed candidates when outcome is discrepancy */ ] }
```

Check ids are a closed list: `kinds_feasible`, `limits_ok`, `k_matches_request`, `method_matches_request`,
`operation_matches_cue`, `named_columns_used`, `no_unrequested_columns`, `language_consistent`, `refusal_cue_respected`.
Each check is a pure function of the request reading, the candidate and the schema; each has its own unit tests.

The Guard preview (`ConfirmationView`) gains read-only provenance fields in a new policy version
(`axiom.guard-policy/3`): `route`, per-slot `how`, and the verdict's check results. The preview digest then covers them, so
the person approves exactly what was shown. Changing the digest invalidates old previews, which the policy version already
does (ADR 0010).

## 5. Bounded plan graph `axiom.plan-graph/1`

For requests that need more than one operation ("look at the relationship, flag unusual years, then report").

```jsonc
{
  "version": "axiom.plan-graph/1",
  "dataset": { "raw_sha256": "…", "logical_sha256": "…" },
  "steps": [
    { "id": "s1", "operation": "relate",   "plan": { /* axiom.plan/1 */ }, "needs": [] },
    { "id": "s2", "operation": "outliers", "plan": { /* Core+ plan */ },     "needs": [] },
    { "id": "s3", "operation": "report",   "plan": { "include": ["s1", "s2"] }, "needs": ["s1", "s2"] }
  ],
  "limits": { "max_steps": 6, "max_depth": 3 },
  "graph_sha256": "…"                                   // over canonical JSON of dataset, steps and limits
}
```

Rules (each testable):

1. A step is exactly one Core plan the engine already accepts, or a report step that only *references* result identities.
   There is no `if`, loop, expression, code, SQL or free parameter.
2. The graph is acyclic and at most six steps. Parameters of a step are fixed at approval time; a parameter that would
   depend on an earlier *result* (for example "cluster only the flagged rows") is not allowed in a graph. It becomes a new
   request after the earlier step, with its own preview.
3. Approval is of `graph_sha256`: the preview lists every bound plan with its plan digest. The person may remove a step
   (which creates a new graph and digest) or cancel. Confirmation is one-shot; each step executes through
   `Guard.confirm`-equivalent binding with its own plan digest, so an executed step is as verifiable as today.
4. Dependency tracking: a step runs only after its `needs` are `completed` with the expected result digests. If the
   dataset changes, every step is stale. If a step fails, dependants are marked `blocked`, nothing else runs, and the
   status is shown honestly.
5. Stale responses: each model or service response carries its request id and the graph digest; a response for a
   superseded graph is dropped (the Guard already does this per request, ADR 0010 revision 2).
6. Resource bound: the total estimated work is the sum of per-step bounds (`Limits`, for example the cluster work cap);
   a graph over the cap is refused before approval.

## 6. `axiom.session/1`: follow-ups without drift

```jsonc
{ "version": "axiom.session/1",
  "dataset_ref": "ds1", "result_refs": ["r1", "r2"], "plan_refs": ["p1"],      // typed references, no text
  "turns": [{ "id": "t7", "request_sha256": "…", "outcome": "plan_previewed", "plan_ref": "p2", "result_ref": null }],
  "limits": { "max_turns": 20, "max_results": 8 } }
```

- A follow-up ("şimdi Spearman", "the same but only the Marmara region", "why?") is resolved by the deterministic layer
  into an *edit of a typed object*: `edit(plan p1, method=spearman)`. It is never "the model remembers". The edit goes
  through `Guard.edit` and yields a new preview and a new digest.
- "Why?" about a result is answered from the result's evidence facts and method cards, not from the model's memory.
- A switch of dataset or result clears the references that no longer exist; a request that depends on one is answered with
  an explicit "that result is no longer open" message.
- Memory bound: the session stores no cell values and no prose from the model. Closing the dataset closes the session
  state that refers to it. Nothing is written to disk unless the person saves.
- Cancellation: a running model request is cancelled by a new request or an explicit cancel, as in ADR 0014 (planner
  cancels Insights).

## 7. `axiom.method-card/1`: local knowledge

```jsonc
{ "version": "axiom.method-card/1", "id": "method.relate.pearson", "card_version": "1.0.0",
  "operation": "relate", "claim_level": "descriptive",       // descriptive | inferential | predictive | causal
  "lang": { "en": { "title": "…", "what": "…", "assumes": ["…"], "limits": ["…"], "misreadings": ["…"] },
            "tr": { "title": "…", "what": "…", "assumes": ["…"], "limits": ["…"], "misreadings": ["…"] } },
  "assumption_checks": [{ "id": "linear_monotone_note", "kind": "note" }, { "id": "n_ge_10", "kind": "computed", "fact": "relate.n" }],
  "follow_ups": ["method.relate.spearman", "method.compare.group_means"],
  "refs": ["REF-0xx"] }
```

- Retrieval is lookup by `id` and by assumption id from the Core result's `operation` and `method`. Free-form questions
  ("what is a rank correlation?") are matched on titles and aliases with a lexical index first. An embedding index is
  considered only if the lexical lookup is shown insufficient on a held-out question list (ARCHITECTURE_OPTIONS.md, L4).
- Every card cites `REF-NNN` entries that were actually consulted, or says `refs: []` and is labelled "project
  convention". A card without a reference cannot make a claim beyond the project's own definitions. No fabricated paper
  may appear; a test checks that every `refs` id exists in `REFERENCES.md`.
- Cards are reviewed by a statistician or economist (a release gate, `RESOURCE_AND_RELEASE_GATES.md`). Turkish text is
  reviewed by a native speaker. Until then they are labelled "unreviewed".

## 8. `axiom.insight/2`: claims, evidence and verification

Today's `axiom.insight/1` keeps facts, templates and the catalogue. Version 2 adds an explicit claim layer so that
multi-result synthesis and any model assistance are checkable.

```jsonc
{ "version": "axiom.insight/2",
  "results": [{ "result_sha256": "…", "operation": "relate" }],        // exact result identities this explains
  "facts": [{ "id": "relate.r", "value": -0.023, "path": "result.r", "columns": ["c3", "c2"], "core": true }],
  "claims": [{
      "id": "k1",
      "predicate": "association_direction",                           // closed list, see below
      "args": { "evidence": ["relate.r"], "direction": "negative", "strength": "negligible" },
      "claim_level": "descriptive",
      "hedge": "none"                                                  // none | tentative | hypothesis
  }],
  "hypotheses": [{ "id": "hyp.rival.third_variable", "requires": ["relate.n"], "status": "hypothesis_not_finding" }],
  "limitations": ["lim.association_not_causation", "lim.small_n"],
  "next_steps": ["next.relate.spearman"] }
```

Closed predicate list (initial): `association_direction`, `association_strength_band`, `group_difference_direction`,
`group_ranking`, `cluster_sizes`, `data_quality_issue`, `undefined_value`, `interval_includes_zero`,
`effect_size_band`, `diagnostic_flag`. Each predicate has a verifier function and bilingual templates.

Verifier (pure code, no model):

```
verify_claims(claims, facts, analysis_kind):
    for c in claims:
        require c.predicate in CLOSED_PREDICATES
        require all(e in facts for e in c.args.evidence)             # evidence exists
        require PREDICATE[c.predicate].check(c.args, facts)           # polarity, bands, signs match the numbers
        require c.claim_level <= analysis_level(analysis_kind)        # descriptive < inferential < predictive < causal
        require not (c.claim_level == "causal")                       # no analysis kind in this application licenses it
        require c.hedge >= MIN_HEDGE[c.claim_level, facts]            # e.g. small n forces "tentative"
    for each rendered sentence: every numeric token == display form of a stored fact value   # already tested today
    return only the claims that passed; each dropped claim is reported in the status, never silently
```

Distinctions kept in the interface and the data: **computed evidence** (facts), **context** (confirmed meanings),
**hypotheses** (conditional, from the catalogue, with the evidence that would be needed to test them), and **model
assistance** (a flag per claim saying who proposed it). A claim proposed by a model and not verified is not shown.
Attribution vocabulary follows the "attributable to identified sources" idea (REF-063): each claim names its evidence.

If no model is available, the deterministic path produces the same structure; the document is just less
personalised. The fallback is always useful.

## 9. `axiom.report/1`

A report is a composition of insights, tables, charts, method cards, assumptions and provenance for a fixed list of
result identities. It has its own identity (`report_sha256`) over its content and the identities it explains; it is not
part of a Passport. Export happens only through a deliberate person action; there is no upload and no automatic
save. A report is regenerated, never edited in place; edits by the person are stored as the person's notes in a
separate field, labelled as such. Tables and charts are Core projections like the R1 read-only projections (ADR 0016).

## 10. Pseudocode: the routing cascade

```
def handle_request(text, ctx, session, dataset):
    rd = understand(text, ctx)                                   # axiom.request/1; pure, deterministic
    if rd.refusal_cues:         return refuse(rd.refusal_cues[0], alternatives_for(rd))
    if rd.clear:                cand = rules_candidate(rd);   route = "rules"
    elif rd.missing_only_parameters:
                                return clarify_with_choices(rd)      # method/k prefilled from the closed sets
    else:
        mask = build_mask(ctx.schema_view, rd.feasibility)           # kinds, limits, available operations
        if not model_ready():   return unavailable(rd)               # truthful status; manual path offered
        cand = constrained_generate(model, messages(text, ctx), mask) # structurally valid by construction
        route = "model"
    verdict = verify(cand, rd, ctx.schema_view)                      # axiom.verdict/1; independent of the model
    if verdict.outcome == "consistent":  return guard.preview(cand, provenance(route, rd, verdict))
    if verdict.outcome == "discrepancy": return clarify_between(verdict.readings)
    return explain(verdict)                                          # infeasible or unsupported, with a safe alternative
```

Invariants (tested without a model): `handle_request` never calls `Guard.confirm`; never returns a plan whose
`kinds_feasible` check failed; a stated `k` or method is never overwritten by either route; with a null model the function
still returns a complete, truthful outcome for every input.

## 11. Pseudocode: stale-response invalidation and graph approval

```
on_request_start(req_id, dataset_sha, graph_sha=None):  guard.begin_request(); register(req_id, dataset_sha, graph_sha)
on_response(req_id, payload):
    if req_id not current or dataset_sha != active.sha or graph_sha != active.graph: drop(payload); return
    process(payload)
on_dataset_change(): cancel_all(); guard.set_dataset(); session.drop_dependent_refs(); context.discard()
approve_graph(graph, token):                       # one-shot
    require token matches pending record, graph_sha256 equals displayed digest, not expired
    for step in topological_order(graph):
        bound = bind_plan(dataset, step.plan)     # revalidate against the current dataset
        require bound.plan_sha256 == displayed[step.id]
        result = engine.execute(dataset, bound)   # exactly as today; one Passport per step
        record(step.id, result.sha256)
```

## 12. Example journeys

All requests below are illustrative. Whether the current application would handle them is stated per step; "planned"
means not implemented. No claim is made about what any model would output.

**J1. Turkish relationship question on a macro table (the request that failed twice).**
Request: "Enflasyon ile ekonomik büyüme arasında bir ilişki var mı?" Dataset: seven numeric columns, no text column.
Understanding layer (planned): `question_type = relationship`, cue `ilişki` strong, mentions `enflasyon` and
`ekonomik büyüme` link to `cpi_inflation_pct` and `gdp_growth_pct` only if the person has confirmed those meanings or the
curated lexicon contains the pair; otherwise they are *suggested* and shown. `feasibility.compare = false`
(`no_text_column`). `method` missing, so the outcome is a targeted clarification with Pearson and Spearman as buttons and
one sentence on what each describes, *not* a refusal and not a Compare plan. The person picks; the Guard preview shows
route `rules`, columns with their provenance, and the missing-data policy; confirmation runs the existing Relate
operation. Today (implemented): the model proposed an infeasible Compare, the validator rejected it, nothing ran.

**J2. Province clustering with an explicit k and an ambiguous column.**
Request: "İlleri nüfus ve kişi başı GSYH (PPS) değerlerine göre 4 kümeye ayır." The extractor reads `k = 4` from "4
kümeye" (`form: digit`). `population_2024` links through the lexicon; "kişi başı GSYH (PPS)" competes between
`gdp_per_capita_pps_2024` and `gdp_per_capita_pps_index_eu27_2024`. Outcome: a clarification that names the two PPS
columns, with `k = 4` already filled and visible, instead of "the cluster count is missing". Once chosen, the existing
Cluster operation runs behind the Guard.

**J3. English comparison with a follow-up.**
"Compare unemployment across regions." Resolver links `unemployment` (confirmed meaning) and `region`; `compare` is
feasible (text column present); `clear = true`; route `rules`, no model call. Follow-up "now only the south": a
*filter by group values* is not an operation the Core has; the layer answers "filtering rows is not supported yet; here is
how to select the columns, or open the file with the rows you want", and records the gap for the roadmap. (Filtering and
subsets are listed in CORE_PLUS_ROADMAP.md as a decision, not assumed.) A follow-up "same, but Spearman" on a Relate
result is an edit of plan `p1` and a new preview.

**J4. Compound economic request (the owner's example).**
"Türkiye'de enflasyon büyümeyi nasıl etkiliyor? İlişkiyi incele, aykırı yılları göster, hangi etkenleri kontrol etmeliyiz ve raporla."
- "nasıl etkiliyor" is a causal question: the layer does not refuse the whole message; it *splits* it into sub-requests
  and answers each honestly: the relationship (supported, descriptive: Relate), unusual years (planned: outlier flags, Core+
  stage 1), "which factors to control" (not a computation; answered from method cards as guidance on confounding and
  rival explanations, labelled as such, with the statement that this application does not estimate causal effects), and
  "report" (planned: report from the executed results).
- The plan graph proposed would be `relate` and `outliers` in parallel and a `report` step that references both; the person
  approves the graph digest. Today only the Relate step exists; the others are stated as planned with a link to the
  roadmap, not simulated.

**J5. Unsupported with a safe alternative.**
"Enflasyonun büyümeye etkisini regresyonla tahmin et." The refusal cue `regression` fires. The reply states that
regression is not available yet (a planned Core+ stage with its own gates), and offers the supported alternative
(correlation, descriptive, no causal reading) as a one-click plan edit. Nothing is run.

## 13. Compatibility with what exists

| Existing | Impact |
|---|---|
| Core plan, result, Passport, canonical JSON | unchanged; new Core+ operations add plan tags (ADR 0019) |
| `axiom.candidate/1`, `axiom.prompt/1`, TR04 pack | unchanged and selectable; the incumbent route stays the rollback |
| Guard policy 2 | extended to policy 3 only for provenance fields; old previews invalidated by version, as designed |
| Studio operation allow-list identical in Python, Rust and TypeScript (test-enforced) | every new operation (`understand_request`, `confirm_graph`, ...) needs the three-way change and its test |
| STUDIO-005 R1 read-only projections | unchanged; the `_latest_view` pointer fix (ticket T0) is independent of this design |
| Insights `axiom.insight/1`, deterministic fallback | stays; version 2 is a superset; the model selection step is demoted pending evidence |
| Existing saved results and Passports | readable; a plan graph and a report are new artefacts, not edits of old ones |
