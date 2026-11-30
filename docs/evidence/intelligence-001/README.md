# INT-001A evidence record

Research and architecture only (Issues #27 and #28). Nothing in this folder is a measurement of AXIOM.

| File | Content |
|---|---|
| [SOURCE_SNAPSHOT.json](SOURCE_SNAPSHOT.json) | Metadata read on 2026-11-30 from public model-hub and package-index APIs and the Apple support page: revisions, licences, safetensors byte totals, parameter counts, config extracts, package versions. No weights, no tokenizer files, no inference, no absolute paths. Estimates are not in this file |

Research documents: [docs/research/intelligence-001/](../../research/intelligence-001/README.md). Claims: C-INT-01 to
C-INT-08 in [CLAIMS.md](../CLAIMS.md). Sources: REF-042 to REF-078 in `REFERENCES.md`.

What was not done: no model run, training or benchmark; no held-out, sealed or validation file was opened; no application
installed; no runtime code, test, lock file or dependency changed; PR #26 and the protected branches were read, not
modified. Status of every claim in the package: proposed.
