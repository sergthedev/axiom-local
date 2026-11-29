"""AXIOM Studio application service (STUDIO-001, ADR 0013).

A persistent local service that sits between the desktop shell and the deterministic Core. It owns
every piece of authoritative state (datasets, the Guard, previews, results, passports) and speaks a
small, versioned, bounded JSON-lines protocol (:mod:`axiom_studio.protocol`) over stdio.

Nothing here computes a statistic that is reported as an analysis result: numbers come from the
unchanged Core through the unchanged Guard. Display aids (preview rows, plot points, display
histograms) are derived from the loaded dataset and are labelled as such.
"""

PROTOCOL_VERSION = "axiom.studio/1"
SERVICE_VERSION = "0.1.0"
