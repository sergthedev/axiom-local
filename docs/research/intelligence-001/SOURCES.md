# INT-001A: source map and reading depth

Every external source used by this package is registered in [`REFERENCES.md`](../../../REFERENCES.md) (REF-042 to
REF-078 are new; earlier IDs are reused). Access date for all new entries: 2026-11-30. Machine-readable model, package
and hardware metadata: [`SOURCE_SNAPSHOT.json`](../../evidence/intelligence-001/SOURCE_SNAPSHOT.json).

This file states **how deeply each source was read**, because a citation of a title is weaker than a citation of a page
that was read. Depth vocabulary: **read** (the text of the page or card was read in this research); **abstract** (only
the abstract or listing was read; no claim goes beyond it); **metadata** (a machine-readable record such as the Hub or
PyPI API; licence, size and revision only); **bibliographic** (a Crossref record confirming authors, venue, year and
DOI; the paper was **not** re-read, and the package states only what the record and the method's textbook identity
support).

## 1. Sources by topic

| Topic | REF | Depth | What the package relies on it for |
|---|---|---|---|
| Incumbent model, adapter, training and serving stack | REF-033, REF-034, REF-035, REF-032 | read / metadata | Qwen3-1.7B licence, architecture (layers, KV heads, head size), mlx-lm version and `generate_step` surface; REF-032 is the 0.6B card (not the incumbent) |
| Candidate planner models | REF-042, REF-043, REF-044 | read (card) + metadata | Licences, parameter counts, safetensors bytes, hybrid linear-attention layer counts, revisions |
| Other small models, embedding models | REF-045, REF-046 | metadata only | Licences and sizes; **no capability claim** is made for these |
| Hardware | REF-047, REF-049 | read | Memory bandwidth and unified-memory capacity of the target Mac; MLX memory-management behaviour |
| Local runtime | REF-048 | read | `logits_processors` hook of `generate_step` and `stream_generate`; absence of a built-in grammar option |
| Constrained generation | REF-051, REF-052, REF-053, REF-054 | read (READMEs / docs); abstract (REF-052 paper) | What each engine requires (torch, wheels, licence, integration point); no speed claim is repeated from a README |
| Constrained generation research | REF-055, REF-056, REF-057, REF-058 | abstract | Constrained decoding can enforce a grammar (PICARD, GCD); coverage of schema features differs by engine (JSONSchemaBench); format restriction can lower reasoning accuracy (REF-058). The last is why ADR 0018 requires a constrained-versus-unconstrained comparison |
| Schema-conditioned parsing and routing | REF-059, REF-060 | abstract | Schema linking as a separate step (RESDSQL, DIN-SQL); out-of-scope detection as a measured task (CLINC150-OOS) |
| Turkish language resources | REF-061, REF-062 | abstract | A Turkish benchmark and a Turkish embedding benchmark exist; neither is the project's evaluation and neither is used to rank models for AXIOM |
| Attribution and hallucination | REF-063, REF-064 | abstract | Vocabulary for "attributable to a source" and for unfaithful generation; basis of the claim-predicate approach |
| Inference and effect sizes | REF-065, REF-073, REF-074, REF-075 | bibliographic (065, 073, 074); read (075, scipy manual) | Welch statistic and degrees of freedom; Cohen-type and Hedges-corrected effect sizes; the scipy call that is the independent oracle |
| Multiple testing, p-values | REF-066, REF-072 | bibliographic | Benjamini-Hochberg procedure identity; the ASA statement's six principles as the product-language basis (D-6) |
| Regression and standard errors | REF-067, REF-068, REF-076, REF-078 | bibliographic (067, 068); read (076, 078) | HC3 estimator identity and small-sample guidance; statsmodels as a development-only oracle; NIST certified regression datasets |
| Time series | REF-069, REF-070, REF-071, REF-077 | bibliographic (069-071); read (077) | Spurious-regression warning, ADF and KPSS identities, benchmark-forecast definitions |
| Project-internal decisions | REF-021, REF-031 | read (published lead comments) | Technical-lead decisions that earlier ADRs rest on |
| Repository evidence (not external) | n/a | read | ADRs, DR syntheses, EXP and TR records, STUDIO-005 evidence, Issues #27 and #28; cited by path in each document |

## 2. What was not read, and what that limits

- **Not opened:** the held-out and sealed corpus files (never), the TR04 adapter weights, the training and validation
  rows (only their documented properties), the model weights of any candidate.
- **Bibliographic-only methods papers (REF-065 to REF-074).** The package uses these as identity pointers for
  well-established methods. Before a method card for one of them is written, the primary text or a standard textbook
  must be read and cited by the card author (Core+ roadmap, section on method cards).
- **Vendor and project READMEs (REF-051 to REF-054, REF-048).** They describe what the project says it does. No
  throughput, accuracy or memory figure from a README is used as a measurement of AXIOM's situation; every such figure
  is a hypothesis to measure later (ticket T5 for compatibility, the later bake-off for speed).
- **mlx-lm support for `qwen3_5` and `gemma4` architectures is unverified.** The Hub configuration names the
  architecture; whether the installed mlx-lm 0.32.2 loads it could not be checked from this environment (no local
  device folder was reachable, and no import or download is allowed in this phase). It is ticket T5.
- **Apple support page (REF-047)** was reachable only through the device's built-in browser pane; the container's
  proxy blocks that host.
- **Search coverage.** Web search and the Hub, PyPI, arXiv and raw-file endpoints were used. Search results are not a
  systematic review: absence of a source here means it was not found or not needed, not that it does not exist. No
  model or benchmark ranking from a leaderboard is used.
- **Dates.** Model cards, package versions and documentation change. Every revision, version and access date is in
  `REFERENCES.md` and `SOURCE_SNAPSHOT.json`; a later reader must re-check them before acting.
- **No AI-generated source.** No claim rests on a model's recollection. Where this package states a number from
  training-data recollection it would be a defect; the claims register entries (C-INT-01 to C-INT-08) say what is
  proposed and what is measured, and none is measured by this phase.

## 3. Licences, in one place

| Item | Licence per the source above | Consequence |
|---|---|---|
| Qwen3-1.7B, Qwen3.5 family, Qwen3-4B-Instruct-2507, Qwen3-Embedding-0.6B | Apache-2.0 | no obstacle to local use; redistribution of a pack still needs the licence text and revision recorded |
| Gemma 4 E2B / E4B | Apache-2.0 per the Hub record | verify the licence text again at pack time |
| Phi-4-mini | MIT | no obstacle |
| multilingual-e5-small, bge-m3 | MIT per the Hub record | verify at pack time |
| embeddinggemma-300m | gated Gemma licence | **excluded** from shortlist unless the owner accepts the terms |
| llguidance | MIT | acceptable if adopted (ADR 0018 fallback) |
| xgrammar | Apache-2.0, requires torch | rejected for the Studio runtime (size, ADR 0012) |
| statsmodels | BSD-3-Clause | development oracle only (ADR 0019) |
| NIST StRD data | public information that may be distributed or copied, credit requested (REF-018) | usable as test data with attribution; already vendored for ADR 0004 |

Licence rows are read from the Hub and PyPI records on the access date; they are not legal advice and the owner
decides before any pack is redistributed.
