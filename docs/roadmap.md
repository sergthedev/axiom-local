# Roadmap

Status below describes the integration candidate, not the default branch or a shipped release. All work remains subject to the research and review gates.

| Phase | Content | Status |
|---|---|---|
| P0 | Repository governance and CI | Accepted |
| P1 | Deterministic Core: Inspect, Relate, Compare, Cluster | Accepted; merged baseline |
| P2 | Passport, replay and cross-platform comparison | Accepted; merged baseline |
| P3 | Correlation matrix | Implemented in candidate; manual route, expert and native QA pending. Outlier flags deferred |
| P4 | Router contract, schema projection and Guard | Implemented; composed candidate |
| P5 | AXBENCH research benchmark | Draft tooling; no independent final accuracy claim |
| P6 | AX-01 model development | Exploratory LoRA runs recorded separately; validated model selection and independent evaluation pending |
| P7 | Apple Silicon desktop | Existing prototype; latest composed native build and QA pending |
| P8 | Windows desktop | Not implemented; Core CI is not desktop support |
| P9 | Intelligence extensions | T0–T7 composed; shadow/mock-only reader, verifier, constraint and adapter; independent evaluation preparation only |
| P10 | Final integration QA, staging, release review | Q3/Q4 composed; offline QA and handoff recorded on PR #49 at `7cd36542`; staged Apple Silicon build, native QA and release acceptance pending |

See [FINAL-001](https://github.com/sergthedev/axiom-local/issues/47), [integration candidate](https://github.com/sergthedev/axiom-local/pull/49) and [remaining gaps](evidence/final-001/Q4_GAP_STATUS.md). See the [pinned offline QA report](https://github.com/sergthedev/axiom-local/blob/7cd36542b760669bd2436ef1605c370a065c118f/docs/evidence/final-001/Q5_QA_REPORT.md). Not planned within current scope: authentication, cloud, telemetry, API keys, arbitrary code execution, RAG, forecasting.
