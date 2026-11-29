import { ArrowRight, Copy, Sparkles, TriangleAlert, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  INSIGHT_CONTEXT_TAGS,
  type AnalysisPayload,
  type InsightContextEntry,
  type InsightContextTag,
  type InsightDoc,
  type InsightReply,
  type Language,
} from "../bridge/types";
import { SubBrand } from "../components/SubBrand";
import { Badge, Button, Segmented, Tooltip } from "../components/ui";
import { formatSeconds, shortHash } from "../lib/format";
import { maybeTranslate } from "../i18n";
import { Ax01StatusPill } from "../components/Ax01Status";
import { useStudio } from "../state/studio";

/** Context a person gave for columns of one analysis; kept for the session so it survives screen changes. */
const contextMemory = new Map<string, InsightContextEntry[]>();

type Phase =
  | { kind: "loading" }
  | { kind: "ready"; doc: InsightDoc; cached: boolean }
  | { kind: "error"; code: string };

function plainText(doc: InsightDoc, t: (k: never) => string): string {
  void t;
  const lines = [doc.headline, ""];
  doc.findings.forEach((f) => lines.push(`- ${f.text}`));
  lines.push("", ...doc.hypotheses.map((h) => `? ${h.text}`), "", ...doc.limitations.map((l) => `! ${l.text}`));
  doc.next.forEach((n) => lines.push(`> ${n.text}`));
  lines.push("", ...doc.notices);
  return lines.join("\n");
}

/** The interpretation layer for one result. The Core result above it is the only source of every number. */
export function InsightsPanel({ analysis }: { analysis: AnalysisPayload }) {
  const { state, t, bridge, prefillBuilder, go, setSettings, setInsightActivity } = useStudio();
  // The text follows the application language; the person may read it in the other one without changing the app.
  const [override, setOverride] = useState<{ lang: Language; appLang: Language } | null>(null);
  const lang: Language = override && override.appLang === state.settings.language ? override.lang : state.settings.language;
  const setLang = (l: Language) => setOverride({ lang: l, appLang: state.settings.language });
  const [context, setContext] = useState<InsightContextEntry[]>(() => contextMemory.get(analysis.analysis_id) ?? []);
  const [retry, setRetry] = useState(0);
  const [stored, setStored] = useState<{ key: string; phase: Phase } | null>(null);
  const [asking, setAsking] = useState(false);
  const [copied, setCopied] = useState(false);
  // What the last "Refine with AX-01" did, shown where the person pressed it, with the measured wall time.
  const [outcome, setOutcome] = useState<{ key: string; text: string; tone: "ok" | "fallback" } | null>(null);
  const seq = useRef(0); // a newer request makes every older answer stale
  const autoAsked = useRef<string>("");
  const enabled = state.settings.insights_enabled !== false; // an older settings file has no such key: default on
  const ready = state.ax01?.state === "ready";
  const key = `${analysis.analysis_id}|${lang}|${JSON.stringify(context)}`;
  const phase = useMemo<Phase>(() => (stored && stored.key === key ? stored.phase : { kind: "loading" }), [stored, key]);

  const params = useMemo(
    () => ({ analysis_id: analysis.analysis_id, language: lang, context }),
    [analysis.analysis_id, lang, context],
  );

  useEffect(() => {
    if (!enabled) return;
    const mine = ++seq.current;
    void bridge.call<InsightReply>("insight_get", params).then((r) => {
      if (mine !== seq.current) return; // stale: the person changed language, context or result meanwhile
      setStored({ key, phase: r.ok ? { kind: "ready", doc: r.result.insight, cached: r.result.cached } : { kind: "error", code: r.error.code } });
    });
  }, [bridge, params, enabled, key, retry]);

  const ask = useCallback(async () => {
    if (asking) return;
    const mine = ++seq.current;
    setAsking(true);
    setInsightActivity(true);
    const started = performance.now();
    const r = await bridge.call<InsightReply>("insight_generate", params);
    const appLang = state.settings.language; // the outcome speaks the app language, like the button
    const time = formatSeconds((performance.now() - started) / 1000, appLang);
    setAsking(false);
    setInsightActivity(false);
    if (mine !== seq.current) return;
    if (r.ok) {
      const fb = r.result.status === "cancelled" ? "cancelled" : r.result.status === "ok" ? null : (r.result.insight.fallback ?? "model_error");
      const text = fb === null ? t("insights.outcome.ok", { time }) : (maybeTranslate(appLang, `insights.outcome.${fb}`, { time }) ?? t("insights.outcome.model_error", { time }));
      setOutcome({ key, text, tone: fb === null ? "ok" : "fallback" });
    } else {
      setOutcome({ key, text: t("insights.outcome.error", { code: r.error.code, time }), tone: "fallback" });
    }
    setStored({ key, phase: r.ok ? { kind: "ready", doc: r.result.insight, cached: r.result.cached } : { kind: "error", code: r.error.code } });
  }, [asking, bridge, params, key, state.settings.language, t, setInsightActivity]);

  // Leaving the result while a request runs must not leave every status saying "working".
  useEffect(() => () => setInsightActivity(false), [setInsightActivity]);

  const cancel = useCallback(async () => {
    await bridge.call("insight_cancel", {});
  }, [bridge]);

  // Optional automatic request: once per result/language/context, only when the setting is on and the model is ready.
  useEffect(() => {
    if (!enabled || !state.settings.insights_auto_model || !ready || phase.kind !== "ready") return;
    if (phase.doc.source === "ax01" || autoAsked.current === key) return;
    autoAsked.current = key;
    void ask();
  }, [enabled, state.settings.insights_auto_model, ready, phase, key, ask]);

  const involved = useMemo(() => {
    if (phase.kind !== "ready") return [] as string[];
    return Array.from(new Set(phase.doc.evidence.flatMap((e) => e.columns)));
  }, [phase]);

  const setTag = (column: string, tag: InsightContextTag | "") => {
    const next = context.filter((c) => c.column !== column);
    if (tag) next.push({ column, tag });
    contextMemory.set(analysis.analysis_id, next);
    setContext(next);
  };

  if (!enabled) {
    return (
      <section className="insights insights-off" aria-label={t("insights.title")}>
        <p className="muted">{t("insights.off")}</p>
        <button type="button" className="link-btn" onClick={() => go("settings")}>{t("insights.offAction")}</button>
      </section>
    );
  }

  const doc = phase.kind === "ready" ? phase.doc : null;
  const canOpen = !!analysis.dataset_loaded;
  return (
    <section className="insights" aria-labelledby="insights-title" aria-busy={phase.kind === "loading" || asking}>
      <header className="insights-head">
        <div>
          <h2 id="insights-title">{t("insights.title")}</h2>
          <p className="muted small">{t("insights.lede")}</p>
        </div>
        <div className="row-gap insights-controls">
          <Segmented label={t("insights.language")} value={lang} onChange={setLang} options={[{ value: "en", label: "EN" }, { value: "tr", label: "TR" }]} />
          {asking ? (
            <Button size="sm" icon={<X size={14} aria-hidden />} onClick={() => void cancel()}>{t("insights.cancel")}</Button>
          ) : (
            <Tooltip label={ready ? t("insights.askNote") : t("insights.needModel")}>
              <span>
                <Button size="sm" icon={<Sparkles size={14} aria-hidden />} disabled={!ready || phase.kind !== "ready"} onClick={() => void ask()}>{t("insights.refine")}</Button>
              </span>
            </Tooltip>
          )}
        </div>
      </header>

      {asking && <p className="faint small insights-outcome" role="status"><Ax01StatusPill compact /></p>}
      {!asking && outcome && outcome.key === key && <p className={`small insights-outcome ${outcome.tone}`} role="status">{outcome.text}</p>}
      {phase.kind === "loading" && <p className="faint" role="status">{t("insights.loading")}</p>}
      {phase.kind === "error" && (
        <p className="inline-alert bad" role="alert">
          <TriangleAlert size={14} aria-hidden /> {t("insights.error", { code: phase.code })}
          <button type="button" className="link-btn" onClick={() => setRetry((n) => n + 1)}>{t("insights.retry")}</button>
        </p>
      )}

      {doc && (
        <div className="insights-body" lang={doc.language}>
          <div className="row-gap insights-source">
            {doc.source === "ax01" ? <SubBrand name="ax01" size={13} /> : <SubBrand name="core" size={13} />}
            <Badge tone={doc.source === "ax01" ? "info" : "neutral"}>{t(doc.source === "ax01" ? "insights.source.ax01" : "insights.source.deterministic")}</Badge>
          </div>
          <p className="insights-headline selectable">{doc.headline}</p>

          <nav className="insights-index" aria-label={t("insights.sections")}>
            {([
              ["obs", t("insights.section.observations"), doc.findings.length],
              ["hyp", t("insights.section.hypotheses"), doc.hypotheses.length],
              ["lim", t("insights.section.limitations"), doc.limitations.length],
              ["next", t("insights.section.next"), doc.next.length],
            ] as [string, string, number][]).map(([id, label, n]) => (
              <button key={id} type="button" className="chip" onClick={() => document.getElementById(`insights-${id}-${analysis.analysis_id}`)?.scrollIntoView?.({ block: "start", behavior: "smooth" })}>
                {label} <span className="num faint">{n}</span>
              </button>
            ))}
          </nav>

          <h3 id={`insights-obs-${analysis.analysis_id}`}>{t("insights.section.observations")}</h3>
          <ul className="insight-list">
            {doc.findings.map((f) => (
              <li key={f.id} className="insight-item">
                <span className="insight-tag obs">{t("insights.tag.observation")}</span>
                <span className="selectable">{f.text}</span>
                <details className="insight-evidence">
                  <summary>{t("insights.evidence")} {f.evidence.join(", ")}</summary>
                  {f.evidence.map((id) => {
                    const ev = doc.evidence.find((e) => e.id === id);
                    return ev ? (
                      <div key={id} className="faint small">
                        <p>{t("insights.evidenceHint")}</p>
                        <p className="mono">{ev.path}</p>
                        <pre className="mono small insight-values">{JSON.stringify(ev.values, null, 1)}</pre>
                      </div>
                    ) : null;
                  })}
                </details>
              </li>
            ))}
          </ul>

          <h3 id={`insights-hyp-${analysis.analysis_id}`}>{t("insights.section.hypotheses")}</h3>
          <ul className="insight-list">
            {doc.hypotheses.map((h) => (
              <li key={h.id} className="insight-item">
                <span className="insight-tag hyp">{t("insights.tag.hypothesis")}</span>
                <span className="selectable">{h.text}</span>
              </li>
            ))}
          </ul>

          <details className="insights-context">
            <summary>{t("insights.context")}</summary>
            <p className="faint small">{t("insights.contextHint")}</p>
            <div className="insights-context-grid">
              {involved.map((col) => {
                const current = context.find((c) => c.column === col)?.tag ?? "";
                return (
                  <label key={col} className="field-inline">
                    <span className="mono small">{col}</span>
                    <select value={current} onChange={(e) => setTag(col, e.target.value as InsightContextTag | "")} aria-label={col}>
                      <option value="">{t("insights.contextNone")}</option>
                      {INSIGHT_CONTEXT_TAGS.map((tag) => (
                        <option key={tag} value={tag}>{t(`insights.tag.${tag}` as "insights.tag.income")}</option>
                      ))}
                    </select>
                  </label>
                );
              })}
            </div>
          </details>

          <h3 id={`insights-lim-${analysis.analysis_id}`}>{t("insights.section.limitations")}</h3>
          <ul className="insight-list">
            {doc.limitations.map((l) => (
              <li key={l.id} className="insight-item"><span className="selectable">{l.text}</span></li>
            ))}
          </ul>

          <h3 id={`insights-next-${analysis.analysis_id}`}>{t("insights.section.next")}</h3>
          <ul className="insight-list">
            {doc.next.map((n) => (
              <li key={n.id} className="insight-item">
                <span className="selectable">{n.text}</span>
                {n.plan ? (
                  <span className="insight-act">
                    <Tooltip label={canOpen ? t("insights.openHint") : t("insights.needDataset")}>
                      <span>
                        <Button size="sm" icon={<ArrowRight size={14} aria-hidden />} disabled={!canOpen} onClick={() => void prefillBuilder(n.plan!, analysis.dataset_loaded)}>{t("insights.openInAnalysis")}</Button>
                      </span>
                    </Tooltip>
                  </span>
                ) : (
                  <span className="faint small">{t("insights.future")}</span>
                )}
              </li>
            ))}
          </ul>

          <div className="insights-notes faint small">
            {doc.notices.map((n, i) => <p key={i}>{n}</p>)}
            <p>{t("insights.notPassport")}</p>
            <p className="mono">
              {t("insights.identity")} {shortHash(doc.identity.insight_sha256)} · {t("insights.resultIdentity")} {doc.identity.result_sha256 ? shortHash(doc.identity.result_sha256) : "—"} · {doc.identity.template_version} · {doc.identity.catalogue_version}
              {doc.model && ` · ${doc.model.pack_id} ${doc.model.pack_version} · ${doc.model.prompt}`}
            </p>
          </div>
          <div className="row-gap">
            <Button
              size="sm"
              icon={<Copy size={14} aria-hidden />}
              onClick={() => {
                void navigator.clipboard?.writeText(plainText(doc, t as never)).then(() => {
                  setCopied(true);
                  window.setTimeout(() => setCopied(false), 1500);
                });
              }}
            >
              {copied ? t("insights.copied") : t("insights.copy")}
            </Button>
            <button type="button" className="link-btn" title={t("insights.hideHint")} onClick={() => void setSettings({ insights_enabled: false })}>{t("insights.hide")}</button>
          </div>
        </div>
      )}
    </section>
  );
}
