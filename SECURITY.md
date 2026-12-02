# Security Policy

AXIOM is pre-release research software with a deterministic analysis engine and an experimental desktop interface. The experimental research preview v0.2.0-preview.1 is not a supported production release; security fixes are best-effort.

## Reporting a vulnerability

Please do not open a public issue for a suspected vulnerability. Use GitHub's private vulnerability reporting if enabled, or contact the repository owner through a private channel. No separate security contact is published.

## Design constraints

- The application runtime must not use telemetry, cloud inference or external APIs.
- Model-generated code must never be executed.
- Analysis plans require validation and explicit confirmation before dispatch.
- No credentials, personal data or absolute local paths belong in the repository.

The optional model pack is separately verified. CI and identity hashes do not replace security or native release review.
