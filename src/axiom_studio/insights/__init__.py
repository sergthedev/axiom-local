"""AX-01 Insights (STUDIO-004): evidence-grounded bilingual interpretation of a completed Core result.

Everything user-visible is built from the *trusted* Core result held by the service, never from numbers sent by
the interface or produced by a model. The deterministic path (``compose``) always works without any model. The
optional model path only *selects and orders* pre-computed, evidence-linked findings, hypotheses and follow-ups
by id (``model``); the engine validates the ids and renders every number and sentence from localized templates.
Nothing here computes a new statistic, runs an analysis, executes anything or touches the Core's result identity
or the Passport. See docs/decisions/0015-ax01-insights.md.
"""

INPUT_VERSION = "axiom.insight.input/1"
CANDIDATE_VERSION = "axiom.insight.candidate/1"
INSIGHT_VERSION = "axiom.insight/1"
PROMPT_VERSION = "axiom.insight.prompt/1"
TEMPLATE_VERSION = "axiom.insight.templates/3"  # /2: correlation-matrix templates (Issue #34); /3: ties and scope named in compare and cluster extremes, relate small-n caution, exact band-boundary wording (FINAL-001 Q4)
CATALOGUE_VERSION = "axiom.insight.catalogue/1"
LANGUAGES = ("en", "tr")
