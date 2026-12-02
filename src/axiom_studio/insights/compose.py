"""Assemble the ``axiom.insight/1`` document from a Core result (deterministic; no model is needed).

The document restates computed values, offers conditional hypotheses and supported follow-up analyses, and lists the
limitations that apply. A model may only *select and order* ids from the candidate lists built here (see
``model.py``); it never supplies a sentence or a number, so the same Core result, language, context and selection
always give byte-identical output.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from . import CATALOGUE_VERSION, INSIGHT_VERSION, LANGUAGES, TEMPLATE_VERSION
from .catalogue import (
    CONTEXT_TAGS,
    FOLLOWUPS,
    FUTURE_RESEARCH,
    MAX_CONTEXT_ENTRIES,
    applicable_hypotheses,
)
from .facts import EvidenceError, build_facts, clean_name
from .texts import (
    FALLBACK_REASONS,
    LIMITATIONS,
    NOTICES,
    RELATE_SMALL_N,
    RELATE_SMALL_N_LIMITATION,
    headline,
    render_fact,
)

MAX_FINDINGS = 14
DEFAULT_HYPOTHESES = 4
MAX_HYPOTHESES = 5
DEFAULT_NEXT = 3
MAX_NEXT = 4
SHA = re.compile(r"[0-9a-f]{64}")


class InsightError(ValueError):
    """An Insights request is malformed (stable ``code`` for the service layer)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def validate_language(language: Any) -> str:
    if language not in LANGUAGES:
        raise InsightError("invalid_language", "language must be 'en' or 'tr'")
    return language


def validate_context(context: Any, columns: list[str]) -> dict[str, str]:
    """A closed ``[{column, tag}]`` list: columns of this result, tags from the fixed vocabulary, nothing else."""
    if context in (None, []):
        return {}
    if not isinstance(context, list) or len(context) > MAX_CONTEXT_ENTRIES:
        raise InsightError("invalid_context", "context must be a short list")
    known = {clean_name(c) for c in columns}
    out: dict[str, str] = {}
    for item in context:
        if not isinstance(item, dict) or set(item) != {"column", "tag"}:
            raise InsightError("invalid_context", "each context entry needs exactly column and tag")
        col, tag = item["column"], item["tag"]
        if not isinstance(col, str) or clean_name(col) not in known or tag not in CONTEXT_TAGS:
            raise InsightError("invalid_context", "unknown column or tag")
        out[clean_name(col)] = tag
    return out


def candidates(
    core: dict[str, Any], context: dict[str, str], hints: dict[str, Any] | None = None
) -> dict[str, Any]:
    """The closed id lists a model may choose from, plus the facts they refer to."""
    facts, truncated, _ = build_facts(core)
    op = core["operation"]
    hyps = applicable_hypotheses(op, facts, context)
    nexts = []
    for f in FOLLOWUPS:
        if op in f.ops:
            plan = f.build(core, hints or {})
            if plan is not None:
                nexts.append((f, plan))
    return {"facts": facts, "truncated": truncated, "hypotheses": hyps, "next": nexts, "op": op}


def _evidence_entry(fact: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": fact["id"],
        "kind": fact["kind"],
        "path": fact["path"],
        "columns": fact["columns"],
        "values": fact["values"],
    }


def compose(
    core: dict[str, Any],
    language: str,
    context: dict[str, str] | None = None,
    *,
    selection: dict[str, list[str]] | None = None,
    hints: dict[str, Any] | None = None,
    fallback: str | None = "not_requested",
    result_sha256: str | None = None,
    model: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the insight document. ``selection`` (validated ids) switches the source label to ``ax01``."""
    language = validate_language(language)
    context = context or {}
    cand = candidates(core, context, hints)
    facts, op = cand["facts"], cand["op"]
    by_id = {f["id"]: f for f in facts}
    core_facts = [f for f in facts if f["core"]]
    rest = [f for f in facts if not f["core"]]
    if selection is not None:
        chosen = [by_id[i] for i in selection["highlights"] if i in by_id and not by_id[i]["core"]]
        shown = (core_facts + chosen)[:MAX_FINDINGS]
    else:
        shown = (core_facts + rest)[:MAX_FINDINGS]
    findings = [
        {"id": f["id"], "text": render_fact(f, language), "evidence": [f["id"]], "core": f["core"]}
        for f in shown
    ]

    hyp_all = {h.id: h for h in cand["hypotheses"]}
    if selection is not None and selection["hypotheses"]:
        hyps = [hyp_all[i] for i in selection["hypotheses"] if i in hyp_all][:MAX_HYPOTHESES]
    else:
        hyps = list(hyp_all.values())[:DEFAULT_HYPOTHESES]
    hypotheses = [
        {"id": h.id, "text": h.text[language], "economic": h.economic, "label": "hypothesis"}
        for h in hyps
    ]

    next_all = {f.id: (f, plan) for f, plan in cand["next"]}
    if selection is not None and selection["next"]:
        picked = [next_all[i] for i in selection["next"] if i in next_all][:MAX_NEXT]
    else:
        picked = list(next_all.values())[:DEFAULT_NEXT]
    nxt = [
        {"id": f.id, "text": f.text[language], "plan": plan, "kind": "analysis"}
        for f, plan in picked
    ]
    for fid, fr in FUTURE_RESEARCH.items():
        if op in fr["ops"]:
            nxt.append(
                {"id": fid, "text": fr["text"][language], "plan": None, "kind": "future_research"}
            )

    limits = [
        {"id": i, "text": t[language]} for i, t in LIMITATIONS["all"] + LIMITATIONS.get(op, [])
    ]
    if cand["truncated"]:
        limits.append({"id": "l.truncated", "text": _truncation_text(cand["truncated"], language)})
    if any(
        (f["kind"] == "relate.association" and f["values"]["undefined"])
        or f["kind"] == "corr_matrix.undefined"
        for f in facts
    ):
        limits.append(
            {
                "id": "l.undefined",
                "text": "A value the Core marked undefined stays undefined here; nothing was estimated in its place."
                if language == "en"
                else "Core'un tanımsız işaretlediği bir değer burada da tanımsız kalır; yerine tahmin yapılmadı.",
            }
        )
    if any(
        f["kind"] == "relate.association"
        and isinstance(f["values"]["n_used"], int)
        and f["values"]["n_used"] < RELATE_SMALL_N
        for f in facts
    ):
        limits.append({"id": "l.relate_n", "text": RELATE_SMALL_N_LIMITATION[language]})
    source = "ax01" if selection is not None else "deterministic"
    notices = [NOTICES["legend"][language], NOTICES["source." + source][language]]
    if source == "ax01":
        notices.append(NOTICES["ax01_note"][language])
    elif fallback:
        notices.append(FALLBACK_REASONS[fallback][language])
    if not context:
        notices.append(NOTICES["context_hint"][language])

    doc: dict[str, Any] = {
        "version": INSIGHT_VERSION,
        "language": language,
        "operation": op,
        "source": source,
        "fallback": None if source == "ax01" else fallback,
        "headline": headline(op, facts, language),
        "findings": findings,
        "hypotheses": hypotheses,
        "limitations": limits,
        "next": nxt,
        "notices": notices,
        "evidence": [_evidence_entry(f) for f in facts],
        "context": [{"column": c, "tag": t} for c, t in sorted(context.items())],
        "truncated": cand["truncated"],
        "identity": {
            "result_sha256": result_sha256,
            "template_version": TEMPLATE_VERSION,
            "catalogue_version": CATALOGUE_VERSION,
        },
        "model": model if source == "ax01" else None,
    }
    doc["identity"]["insight_sha256"] = insight_hash(doc)
    return doc


def insight_hash(doc: dict[str, Any]) -> str:
    """Identity of the insight content (separate from the Core result and the Passport hashes)."""
    body = {k: v for k, v in doc.items() if k != "model"}
    body["identity"] = {k: v for k, v in doc["identity"].items() if k != "insight_sha256"}
    text = json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _truncation_text(parts: list[str], language: str) -> str:
    names = {
        "columns": ("columns", "sütun"),
        "groups": ("groups", "grup"),
        "clusters": ("clusters", "küme"),
    }
    listed = ", ".join(names[p][0 if language == "en" else 1] for p in parts if p in names)
    return (
        f"Large result: only the first items of {listed} are described here; the Results screen shows everything the Core computed."
        if language == "en"
        else f"Büyük sonuç: burada yalnızca {listed} öğelerinin ilk kısmı anlatılır; Core'un hesapladığı her şey Sonuçlar ekranında görülür."
    )


__all__ = [
    "EvidenceError",
    "InsightError",
    "candidates",
    "compose",
    "insight_hash",
    "validate_context",
    "validate_language",
]
