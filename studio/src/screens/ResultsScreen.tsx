import { Download, FileCheck2, ScrollText, ShieldCheck, TriangleAlert, BarChart3 } from "lucide-react";
import { useEffect, useState } from "react";
import type {
  AnalysisPayload,
  ClusterResult,
  CompareResult,
  Histogram,
  InspectResult,
  PlotData,
  RelateResult,
  Stats,
} from "../bridge/types";
import { HistogramBars, Legend, RangeRows, ScatterPlot } from "../components/charts";
import { Badge, Button, Card, EmptyState, Hash, KeyValue } from "../components/ui";
import { formatInteger, formatNumber, fullNumber } from "../lib/format";
import { useStudio } from "../state/studio";

const STAT_KEYS: (keyof Stats)[] = ["min", "q1", "median", "mean", "q3", "max", "iqr", "sample_sd", "sample_variance"];

export function ResultsScreen() {
  const { state, t, exportArtifact, createPassport, go } = useStudio();
  const analysis = state.analyses.find((a) => a.analysis_id === state.currentId) ?? state.analyses[0];
  if (!analysis) {
    return (
      <div className="screen">
        <EmptyState icon={<BarChart3 size={22} />} title={t("results.none")} hint={t("results.noneHint")} action={<Button variant="primary" onClick={() => go("builder")}>{t("nav.builder")}</Button>} />
      </div>
    );
  }
  const lang = state.settings.language;
  const op = analysis.operation;
  return (
    <div className="screen results">
      <div className="screen-head">
        <div>
          <p className="eyebrow">{analysis.dataset_name}</p>
          <h1>{t(`op.${op}` as "op.inspect")}</h1>
          <p className="lede">
            {analysis.provenance === "executed" ? t("results.computed") : t("results.saved")}
            {analysis.compute_seconds !== null && ` · ${t("results.seconds", { s: formatNumber(analysis.compute_seconds, lang, 2) })}`}
          </p>
        </div>
        <div className="row-gap">
          <Button icon={<Download size={14} aria-hidden />} onClick={() => void exportArtifact(analysis.analysis_id, "result")}>{t("results.export")}</Button>
          {analysis.passport ? (
            <Button icon={<ShieldCheck size={14} aria-hidden />} onClick={() => go("passports")}>{t("results.viewPassport")}</Button>
          ) : (
            <Button icon={<ShieldCheck size={14} aria-hidden />} disabled={analysis.provenance !== "executed"} onClick={() => void createPassport(analysis.analysis_id)}>{t("results.passport")}</Button>
          )}
        </div>
      </div>

      <div className="identity-strip">
        <Badge tone={analysis.provenance === "executed" ? "success" : "info"} icon={<FileCheck2 size={12} aria-hidden />}>
          {analysis.provenance === "executed" ? t("results.computed") : t("results.saved").split(".")[0]}
        </Badge>
        <span className="faint">{analysis.source === "rules" ? t("results.sourceRules") : t("results.sourceManual")}</span>
        <span className="grow" />
        <span className="faint small">{t("results.resultHash")}</span>
        <Hash value={analysis.result_sha256} label={t("results.resultHash")} />
        {!analysis.saved && analysis.provenance === "executed" && <Badge tone="warning">{analysis.save_error ? t("results.saveFailed", { code: analysis.save_error }) : t("results.notSaved")}</Badge>}
      </div>

      {op === "inspect" && <InspectView analysis={analysis} />}
      {op === "relate" && <RelateView analysis={analysis} />}
      {op === "compare" && <CompareView analysis={analysis} />}
      {op === "cluster" && <ClusterView analysis={analysis} />}

      {analysis.core.warnings.length > 0 && (
        <Card title={t("results.warnings")}>
          <ul className="warnings">
            {analysis.core.warnings.map((w) => (
              <li key={w.code}>
                <TriangleAlert size={14} aria-hidden />
                <span>{w.detail}</span>
                <span className="mono faint small">{w.code}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <Card title={t("results.plan")}>
        <KeyValue
          rows={[
            [t("preview.planDigest"), <Hash key="p" value={analysis.core.inputs.plan_sha256} />],
            [t("dataset.rawHash"), <Hash key="r" value={analysis.core.inputs.raw_sha256} />],
            [t("dataset.rows"), <span key="n" className="num">{formatInteger(analysis.core.inputs.n_rows, lang)}</span>],
            [t("preview.policy"), <span key="v" className="mono faint small">{analysis.core.policy_version} · {analysis.core.schema_version} · {analysis.core.serializer}</span>],
          ]}
        />
        <details className="advanced pad-top">
          <summary><ScrollText size={13} aria-hidden /> JSON</summary>
          <pre className="mono-block selectable">{JSON.stringify(analysis.core.plan, null, 2)}</pre>
        </details>
      </Card>
    </div>
  );
}

function usePlot(analysis: AnalysisPayload, params: Record<string, unknown> = {}) {
  const { bridge } = useStudio();
  const key = `${analysis.analysis_id}:${JSON.stringify(params)}`;
  const [stored, setStored] = useState<{ key: string; plot: PlotData } | null>(null);
  useEffect(() => {
    if (!analysis.dataset_loaded) return;
    let alive = true;
    void bridge
      .call<PlotData>("plot_data", { analysis_id: analysis.analysis_id, ...params })
      .then((r) => alive && r.ok && setStored({ key, plot: r.result }));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bridge, analysis.analysis_id, analysis.dataset_loaded, key]);
  return stored && stored.key === key ? stored.plot : null;
}

function SampleNote({ plot }: { plot: { sampled: boolean; n_shown: number; n_used: number } }) {
  const { t, state } = useStudio();
  const lang = state.settings.language;
  const vars = { shown: formatInteger(plot.n_shown, lang), total: formatInteger(plot.n_used, lang) };
  return <p className="faint small">{plot.sampled ? t("results.sampled", vars) : t("results.allPoints", vars)} {t("results.plotDerived")}</p>;
}

/* ------------------------------------------------------------------ inspect */

function InspectView({ analysis }: { analysis: AnalysisPayload }) {
  const { t, state } = useStudio();
  const lang = state.settings.language;
  const res = analysis.core.result as unknown as InspectResult;
  const plot = usePlot(analysis);
  const hist = new Map<string, Histogram>();
  if (plot?.kind === "histograms") plot.histograms.forEach((h) => hist.set(h.column, h));
  return (
    <>
      <div className="stat-strip">
        <div className="stat"><span className="stat-n num">{formatInteger(res.n_rows, lang)}</span><span className="stat-l">{t("dataset.rows")}</span></div>
        <div className="stat"><span className="stat-n num">{res.columns.length}</span><span className="stat-l">{t("dataset.columns")}</span></div>
        <div className="stat"><span className="stat-n num">{formatInteger(res.columns.reduce((a, c) => a + c.n_missing, 0), lang)}</span><span className="stat-l">{t("dataset.missing")}</span></div>
      </div>
      <div className="inspect-grid">
        {res.columns.map((c) => {
          const h = hist.get(c.name);
          return (
            <Card key={c.name} title={<span className="mono">{c.name}</span>} aside={<Badge tone="neutral">{c.kind === "numeric" ? t("import.numeric") : t("import.text")}</Badge>} className="col-card">
              <p className="faint small num">
                {formatInteger(c.n_valid, lang)} {t("results.valid")} · {formatInteger(c.n_missing, lang)} {t("results.missing")}
              </p>
              <div className="valid-bar" aria-hidden><span style={{ width: `${(c.n_valid / Math.max(1, c.n_total)) * 100}%` }} /></div>
              {c.stats ? (
                <>
                  <dl className="stat-grid">
                    {STAT_KEYS.map((k) => (
                      <div key={k}>
                        <dt>{t(`results.stat.${k}` as "results.stat.min")}</dt>
                        <dd className="num" title={fullNumber(c.stats![k])}>{c.stats![k] === null ? <span className="faint" title={c.undefined?.[k]}>{t("results.undefined")}</span> : formatNumber(c.stats![k], lang, 6)}</dd>
                      </div>
                    ))}
                  </dl>
                  <RangeRows compact rows={[{ key: c.name, label: c.name, stats: c.stats }]} ariaLabel={`${c.name}: ${t("results.groupsHint")}`} />
                  {h && h.counts.length > 0 && (
                    <>
                      <HistogramBars edges={h.edges} counts={h.counts} ariaLabel={`${c.name} histogram`} />
                      <p className="faint small">{t("results.displayHistogram")}</p>
                    </>
                  )}
                </>
              ) : (
                <p className="muted pad-top">{t("results.textColumn")}</p>
              )}
            </Card>
          );
        })}
      </div>
      {!analysis.dataset_loaded && <p className="faint small">{t("results.plotUnavailable")}</p>}
    </>
  );
}

/* ------------------------------------------------------------------ relate */

function RelateView({ analysis }: { analysis: AnalysisPayload }) {
  const { t, state } = useStudio();
  const lang = state.settings.language;
  const r = analysis.core.result as unknown as RelateResult;
  const plot = usePlot(analysis);
  return (
    <>
      <div className="relate-top">
        <Card className="coef-card">
          <p className="eyebrow">{r.method === "pearson" ? t("results.pearson") : t("results.spearman")}</p>
          <p className="coef num" title={fullNumber(r.coefficient)}>{r.coefficient === null ? t("results.undefined") : formatNumber(r.coefficient, lang, 6)}</p>
          {r.undefined && <p className="muted mono small">{r.undefined.code}</p>}
          <p className="muted small">{t("results.notCausal")}</p>
        </Card>
        <Card>
          <KeyValue
            rows={[
              ["X", <span key="x" className="mono selectable">{r.x}</span>],
              ["Y", <span key="y" className="mono selectable">{r.y}</span>],
              [t("results.rowsUsed", { used: formatInteger(r.n_used, lang), total: formatInteger(r.n_rows_total, lang) }), <span key="u" className="num">{formatInteger(r.n_used, lang)}</span>],
              [t("results.excluded", { n: r.n_excluded, x: r.excluded_missing_x_only, y: r.excluded_missing_y_only, b: r.excluded_missing_both }), <span key="e" className="num">{r.n_excluded}</span>],
            ]}
          />
        </Card>
      </div>
      <Card title={`${r.x} × ${r.y}`}>
        {plot?.kind === "scatter" ? (
          <>
            <ScatterPlot xLabel={plot.x} yLabel={plot.y} points={plot.points.map(([x, y]) => ({ x, y }))} ariaLabel={`${t("results.plotDerived")} ${plot.x} / ${plot.y}`} />
            <SampleNote plot={plot} />
          </>
        ) : (
          <p className="faint small">{analysis.dataset_loaded ? t("common.loading") : t("results.plotUnavailable")}</p>
        )}
      </Card>
    </>
  );
}

/* ------------------------------------------------------------------ compare */

function CompareView({ analysis }: { analysis: AnalysisPayload }) {
  const { t, state } = useStudio();
  const lang = state.settings.language;
  const r = analysis.core.result as unknown as CompareResult;
  return (
    <>
      <Card title={`${r.measure} · ${r.group_by}`} aside={<span className="faint num">{r.n_groups} {t("results.group").toLowerCase()}</span>}>
        <RangeRows
          rows={r.groups.slice(0, 40).map((g) => ({ key: g.key, label: g.key, stats: g.stats, detail: `n=${g.n_valid}` }))}
          ariaLabel={`${r.measure} by ${r.group_by}: ${t("results.groupsHint")}`}
        />
        <p className="faint small">{t("results.groupsHint")}</p>
        {r.groups.length > 40 && <p className="faint small">{t("results.groupsCapped", { shown: 40, total: r.groups.length })}</p>}
      </Card>
      <Card>
        <div className="table-wrap">
          <table className="table table-compact">
            <thead>
              <tr>
                <th>{t("results.group")}</th>
                <th className="r">n</th>
                <th className="r">{t("results.missing")}</th>
                {STAT_KEYS.map((k) => <th key={k} className="r">{t(`results.stat.${k}` as "results.stat.min")}</th>)}
              </tr>
            </thead>
            <tbody>
              {r.groups.map((g) => (
                <tr key={g.key}>
                  <td className="selectable">{g.key}</td>
                  <td className="r num">{g.n_valid}</td>
                  <td className="r num">{g.n_missing}</td>
                  {STAT_KEYS.map((k) => (
                    <td key={k} className="r num" title={fullNumber(g.stats[k])}>{g.stats[k] === null ? <span className="faint" title={g.undefined[k]}>—</span> : formatNumber(g.stats[k], lang, 6)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {r.n_missing_group_key > 0 && <p className="faint small pad-top">{t("results.missing")}: {r.n_missing_group_key}</p>}
      </Card>
    </>
  );
}

/* ------------------------------------------------------------------ cluster */

function ClusterView({ analysis }: { analysis: AnalysisPayload }) {
  const { t, state } = useStudio();
  const lang = state.settings.language;
  const r = analysis.core.result as unknown as ClusterResult;
  const [axes, setAxes] = useState<{ x: string; y: string }>({ x: r.features[0]!, y: r.features[1] ?? r.features[0]! });
  const plot = usePlot(analysis, axes);
  return (
    <>
      <div className="stat-strip">
        <div className="stat"><span className="stat-n num">{r.k}</span><span className="stat-l">k</span></div>
        <div className="stat"><span className="stat-n num">{formatInteger(r.n_eligible, lang)}</span><span className="stat-l">{t("results.eligibleRows")}</span></div>
        <div className="stat"><span className="stat-n num" title={fullNumber(r.inertia_standardized)}>{formatNumber(r.inertia_standardized, lang, 6)}</span><span className="stat-l">{t("results.inertia")}</span></div>
      </div>
      <Card title={t("results.centers")} aside={<span className="faint small">{t("results.eligible", { n: formatInteger(r.n_eligible, lang), m: r.n_excluded })}</span>}>
        <div className="table-wrap">
          <table className="table table-compact">
            <thead>
              <tr>
                <th>#</th>
                <th className="r">{t("results.clusterSize")}</th>
                {r.features.map((f) => <th key={f} className="r mono">{f}</th>)}
              </tr>
            </thead>
            <tbody>
              {r.clusters.map((c) => (
                <tr key={c.id}>
                  <td><Badge tone="neutral" icon={<span className="cluster-dot" style={{ background: `var(--series-${(c.id % 8) + 1})` }} aria-hidden />}>{c.id + 1}</Badge></td>
                  <td className="r num">{formatInteger(c.size, lang)}</td>
                  {r.features.map((f) => <td key={f} className="r num" title={fullNumber(c.original_units[f]?.mean)}>{formatNumber(c.original_units[f]?.mean, lang, 6)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <Card
        title={t("results.axes")}
        aside={
          <div className="row-gap">
            <select className="input select input-sm" aria-label="X" value={axes.x} onChange={(e) => setAxes({ ...axes, x: e.target.value })}>
              {r.features.map((f) => <option key={f} value={f}>{f}</option>)}
            </select>
            <select className="input select input-sm" aria-label="Y" value={axes.y} onChange={(e) => setAxes({ ...axes, y: e.target.value })}>
              {r.features.map((f) => <option key={f} value={f}>{f}</option>)}
            </select>
          </div>
        }
      >
        {plot?.kind === "cluster_scatter" ? (
          <>
            <ScatterPlot
              xLabel={plot.x}
              yLabel={plot.y}
              points={plot.points.map(([x, y, g]) => ({ x, y, group: g }))}
              centers={plot.centers.map(([x, y], i) => ({ x, y, group: i }))}
              ariaLabel={`${t("results.axes")}: ${plot.x} / ${plot.y}`}
            />
            <Legend items={r.clusters.map((c) => ({ group: c.id, label: `${c.id + 1} · ${formatInteger(c.size, lang)}` }))} />
            <SampleNote plot={plot} />
          </>
        ) : (
          <p className="faint small">{analysis.dataset_loaded ? t("common.loading") : t("results.plotUnavailable")}</p>
        )}
        <p className="faint small pad-top">{t("results.clusterNote")}</p>
      </Card>
    </>
  );
}
