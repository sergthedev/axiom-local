# Governance status: proposed, accepted and shipped (INT-001B T1)

Issue #31 (parent #27; research #28, draft PR #29). Recorded 2026-11-30. This file states, per item, what is **proposed**,
what the Technical Lead **accepted** (and exactly what that does and does not authorize), and what is **shipped**.
*Shipped* means released to users. Nothing in this table is shipped: every change is on draft branches, unmerged,
uninstalled. It makes **no claim that all earlier ADRs are ratified**: only ADR 0007 and 0008 record owner ratification
(and ADR 0001 a technical-lead acceptance); ADRs 0002 to 0006 and 0009 to 0016 remain **Proposed**.

| Item | Proposed in | Accepted (Issue #31) | Authorizes | Does not authorize | Shipped |
|---|---|---|---|---|---|
| ADR 0017 staged hybrid architecture | INT-001A | yes, as a bounded design decision | design basis for T1 to T3 | any runtime change beyond S0 diagnostics; any model run | no |
| ADR 0018 constrained generation and claim verification | INT-001A | yes, as a bounded design decision | design basis; item 6 (sub-codes and route labels) implemented by T1 | masks, `logits_processors`, a new dependency, any run | no (T1 diagnostics are a draft PR) |
| ADR 0019 Core+ registry, dependency policy, engine identity | INT-001A | yes, with the approved dependency policy | design basis for T4 | any dependency edit now (belongs to T4); any Core+ code; CP2 and later | no |
| ADR 0020 evaluation governance and gates | INT-001A | yes, for protocol preparation only | preparing a protocol and tooling | collection from people, consent, licence, compensation, author count, custody, final thresholds, any model execution | no |
| ADR identifiers | INT-001A note | 0013 and 0014 stay Studio; 0015 to 0020 stay; **0021** reserved for original EXP-TR03 ADR 0013, **0022** for original EXP-TR04 ADR 0014 | the reservation and the provenance map | renaming or rewriting any old record; integrating the experiment branches | no |
| Scope lock amendment | INT-001A D-1 | yes, narrowly | static local versioned method-card lookup; the correlation matrix explicitly authorized under review | RAG, advanced retrieval, forecasting, any other new method | no |
| Stacked draft branch exception | Issue #31 | yes, per issue, named parent | this branch and its draft PR targeting PR #29's branch | merges, rebases, cherry-picks across branches, force-push, work on `main` | no |
| Dependency policy (D-3) | INT-001A | yes (owner-approved) | `scipy` direct pin at the locked 1.18.1, in T4; `statsmodels` and high-precision oracles dev-only when needed; no `pandas` | any `pyproject.toml` or `uv.lock` dependency edit in T1 | no |
| Engine identity change (D-5) | INT-001A | acknowledged for the additive Core+ | a release note and the compatibility rules in ADR 0019 | Passport v2; recomputing historical digests | no |
| Relationship-question policy (D-9) | INT-001A | yes, as design policy | the wording of the policy in ADR 0017 | any change to a live route, Rules v0.1 or the candidate contract | no |
| Insights model selection (D-8) | INT-001A | yes: recommend deterministic order until a blind expert comparison | the recommendation | changing runtime Insights selection (unchanged in T1) | no |
| S0 failure sub-codes, route labels (T1) | INT-001A section 6 item 4 | implemented as a draft PR for review | additive local diagnostics, tests, a ledger template | prompt, validator, model, Guard, result or Passport changes; telemetry; persistent logs | no |
| Evaluation thresholds G-A to G-K | INT-001A | not accepted | nothing | all remain proposals the owner must fix before any collection | no |

## Gates that remain closed

- T2 (Issue #32), T3 (#33), T4 (#34) and T6 (#35) are open and approved **in principle only**; each is blocked until its
  own technical start gate (T2 on the accepted T1 head, T3 on a reviewed T2, T4 and T6 on the T0 and T1 reviews and the
  governance acceptance). **No work on any of them has started.** T5 and T7 are not separately authorized. The reviews of T0
  (draft PR #36, independent fix) and of T1 precede T2 and T3.
  *Update recorded in INT-001B T2:* the sentence above is the state at T1. The T2 start gate was opened by Issue #32
  comment 7292658992 (T1 accepted conditionally; T1 Studio CI deferred until before integration), and T2 is now a draft
  stacked on PR #37, shadow only, under review ([T2_UNDERSTANDING.md](T2_UNDERSTANDING.md)). T3, T4 and T6 have not
  started.
  *Update recorded in INT-001B T3:* T2 was technically accepted for shadow-only scope at `e606b44` (PR #38 comment
  7301985631) and the T3 start gate was opened by Issue #33 comment 7302004528 (T3 only). T3 is now a draft stacked on
  PR #38: an offline automaton and a mock token-mask interface, not wired into any worker or route
  ([T3_CONSTRAINT.md](T3_CONSTRAINT.md)). T4 and T6 have not started; the T1 Studio exact-head CI debt is unchanged.
- Installation of any build, composition of T0 with the research and T1 branches, and any merge each need their own
  reviewed approval.
- Model load, generation, training, benchmark or timing run, validation, held-out or sealed access, human data
  collection, model download and network access in the runtime: none occurred in T1 and none is authorized.

## Decision log (Issue #31, authorized governance decisions)

| ID | Decision | Outcome recorded here |
|---|---|---|
| D-1 | Scope lock amendment | method-card lookup and the correlation matrix only; RAG, advanced retrieval, forecasting excluded; cannot be weakened by other roadmap items |
| D-2 | Move ADR 0017 and 0018 to Accepted | accepted as design decisions, not runtime authorization |
| D-3 | Dependency policy | direct pinned `scipy` (T4), dev-only `statsmodels` and oracles when needed, no `pandas`; T4 text reconciled |
| D-5 | Engine identity | accepted for additive Core+ with compatibility rules; no Passport v2 |
| D-7 | Evaluation governance | ADR 0020 accepted for protocol preparation only; collection and thresholds gated |
| D-8 | Insights selection | recommendation only; runtime unchanged |
| D-9 | Relationship questions | design policy recorded; live routes unchanged |
| D-11 | ADR numbering | 0021 and 0022 reserved, mapping and verification in `docs/decisions/ID_RESERVATIONS.md` |
| D-4, D-6, D-10 | stationarity route, expert reviewer, compute authorization | not decided here; unchanged (D-6 and D-10 need the owner) |

## Discrepancies found while recording (not hidden)

1. ADR 0019 and `CORE_PLUS_ROADMAP.md` call the engine identity field `engine_sha256`. The code records
   `code.package_files_sha256` (`axiom.environment.package_files_sha256`). The acceptance record in ADR 0019 and the roadmap
   cell now use the recorded name. No code uses `engine_sha256`.
2. `TICKETS_AND_DEPENDENCIES.md` T4 said `scipy` stays transitive while ADR 0019 said direct pinned: reconciled in favour of
   the direct pin, with an *Amended* note.
3. The INT-001A research documents describe T1 as "record the code in the status object". The service already returned
   the stable code as `code` on planner reviews and as `error` on Insights replies; T1 adds the closed-list diagnostic
   next to them and leaves those fields unchanged.
