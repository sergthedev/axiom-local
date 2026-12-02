# Experiments

Every experiment gets a manifest copied from [MANIFEST_TEMPLATE.md](MANIFEST_TEMPLATE.md), committed together with
sanitized logs. Failed experiments are recorded too. Training, validation and held-out test data must stay separate.

| ID | Title | Status | Notes |
|----|-------|--------|-------|
| [EXP-001](EXP-001-issue2-numerical-validation/MANIFEST.md) | Issue #2 numerical validation and repeatability | run (one machine) | NIST StRD, exact oracles, thread determinism, fresh-process replay; includes one recorded criterion failure |
| [EXP-002](EXP-002-quartile-confirmation/MANIFEST.md) | Pre-registered quartile confirmation on held-back data | run (one machine) | Falsified the EXP-001 post hoc criterion for NumPy; production quartiles exact |
| [EXP-003](EXP-003-cluster-workload/MANIFEST.md) | K-means wall time versus the workload proxy | run (single runs) | Context for the provisional workload cap, not a run-time guarantee |
| [EXP-004](EXP-004-replay-benchmark/MANIFEST.md) | Issue #3 fresh-process replay, mutation and malformed input | run (one machine) | Pre-registered; 200 of 200 replays byte-identical; mutation criteria met |
| [EXP-005](EXP-005-cross-platform/MANIFEST.md) | Issue #3 cross-platform comparison: macOS arm64 reference vs CI macOS and Windows x64 | run (one CI run per runner) | Pre-registered; 10 of 10 byte-identical on both runners; report-only CI step |
| [EXP-006](EXP-006-review-confirmation/MANIFEST.md) | Issue #3 review corrections: per-run replay evidence, adversarial A1-A3, Windows checkout diagnosis | run (one machine; one CI run per runner) | Pre-registered; 200 of 200 exact with per-run evidence; CRLF cause confirmed and fix verified on both runners |
| [EXP-007](EXP-007-final-audit/MANIFEST.md) | Issue #3 final review and audit: fresh replay smoke, bounded claimed counts, parse memory | run (one machine; one CI run per runner) | Pre-registered; 30 of 30 exact; no allocation grows with claimed `k`; parse amplification up to 25x measured; 457 tests and 10 of 10 exact on both runners |
| [EXP-008](EXP-008-axbench-rule-baseline/MANIFEST.md) | Issue #4 AXBENCH v0.1-draft audit and bilingual rule baseline on validation | run (one machine) | Pre-registered; audit and contamination checks met; rule baseline 72 of 160 exact on validation (400 of 400 on train, where it was tuned); 26 wrong executable proposals, 0 dispatches |
| [EXP-009](EXP-009-untuned-baselines/MANIFEST.md) | Untuned Qwen3 baselines on AXBENCH validation; frozen base-selection rule | run (one machine; exploratory corpus) | Pre-registered protocol and pre-run record; exact match 0.6B 0, 1.7B 12, rules 73 of 160; schema-valid 2 vs 53; 0 dispatches; Qwen3-1.7B selected by the secondary rule; 1.7B attempt 1 externally interrupted and archived, attempt 2 complete |
| [EXP-010](EXP-010-lora-pilot/PROTOCOL.md) | LoRA smoke and pilot | proposed (not run; Phase 3B) | Starts only after EXP-009 and owner approval |
| [EXP-011](EXP-011-axbench-rescore-v02/MANIFEST.md) | EXP-008 rule-baseline predictions rescored with `axbench.score/0.2` | run (one machine) | Pre-registered; same 160 predictions; no metric changed (72 of 160 exact); 0 dispatches |
| [EXP-012](EXP-012-rules-compare-train-diagnosis/MANIFEST.md) | Train-only diagnosis of the rule baseline's Compare cues | run (one machine; exploratory) | Reads train only; 7 of 11 Compare cues are lineage-specific; leave-one-lineage-out 24 of 52 Compare PLANs keep a cue; no rule change |
| [EXP-013](EXP-013-rules-frozen-ai-reviewed/MANIFEST.md) | Rule baseline on the frozen AI-reviewed corpus `axbench/0.1-ai-reviewed` | run (one machine) | Pre-registered; 73 of 160 exact (one corrected request now matches); 0 dispatches; rule reference for EXP-009 on this corpus |
| [EXP-014](EXP-014-corr-matrix-validation/MANIFEST.md) | Issue #34 correlation matrix (`relate.corr_matrix`): exact oracle, kernel identity, metamorphic, diagnostic, caps, R1 identity | run (one machine; CI per runner on the pull request) | Pre-registered; every criterion held; first recorded confirmation run on seeds 9000..9059, worst absolute error 8.9e-15 against the 1e-12 criterion; expert review pending |
