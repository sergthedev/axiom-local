import { BarChart3, Download, FolderOpen, ShieldCheck } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import type {
  AnalysisPayload,
  ClusterResult,
  CompareResult,
  CorrMatrixResult,
  Histogram,
  InspectResult,
  PlotData,
  PlotDomain,
  RelateResult,
  Stats,
} from "../bridge/types";
import { HistogramBars, Legend, RangeRows, ScatterPlot, type AxisScale } from "../components/charts";
import { ClusterMembers } from "../components/ClusterMembers";
import { CorrMatrixView } from "../components/CorrMatrix";
import { Badge, Button, Card, EmptyState, Segmented, Tooltip } from "../components/ui";
import { orderGroups, type GroupOrder } from "../lib/display";
import { formatInteger, formatNumber, fullNumber } from "../lib/format";
import { useStudio } from "../state/studio";
import { InsightsPanel } from "./Insights";

const STAT_KEYS: (keyof Stats)[] = ["min", "q1", "median", "mean", "q3", "max", "iqr", "sample_sd", "sample_variance"];

export function ResultsScreen() {
  const { state, t, exportArtifact, createPassport, go, openMatchingFile } = useStudio();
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
    <div className="screen results" key={analysis.analysis_id}>
      <header className="results-head">
        <div>
          <h1>{t(`op.${op}` as "op.inspect")}</h1>
          <p className="context">
            <span className="selectable">{analysis.dataset_name || "—"}</span>
            <span className="provenance">
              {analysis.provenance === "executed" ? t("results.computed") : t("results.saved").split(".")[0]}
              {analysis.compute_seconds !== null && <><span className="sep" aria-hidden> · </span>{t("results.seconds", { s: formatNumber(analysis.compute_seconds, lang, 2) })}</>}
            </span>
          </p>
        </div>
        <div className="row-gap" style={{ flex: "none" }}>
          <Button size="sm" icon={<Download size={14} aria-hidden />} onClick={() => void exportArtifact(analysis.analysis_id, "result")}>{t("results.export")}</Button>
          {analysis.passport ? (
            <Button size="sm" icon={<ShieldCheck size={14} aria-hidden />} onClick={() => go("passports")}>{t("results.viewPassport")}</Button>
          ) : (
            <Tooltip label={analysis.provenance !== "executed" ? t("results.passportSavedWhy") : t("results.passport")}>
              <span>
                <Button size="sm" icon={<ShieldCheck size={14} aria-hidden />} disabled={analysis.provenance !== "executed"} onClick={() => void createPassport(analysis.analysis_id)}>{t("results.passport")}</Button>
              </span>
            </Tooltip>
          )}
        </div>
      </header>

      {analysis.provenance === "saved_file" && (
        <div className="inline-alert saved-notice" role="note">
          <div>
            <p>{analysis.dataset_loaded ? t("results.savedLinked") : t("results.savedNoFile")}</p>
            {!analysis.passport && <p className="faint small">{t("results.passportSavedWhy")}</p>}
          </div>
          {!analysis.dataset_loaded && (
            <Button size="sm" icon={<FolderOpen size={14} aria-hidden />} onClick={() => void openMatchingFile(analysis.analysis_id)}>{t("members.openFile")}</Button>
          )}
        </div>
      )}

      {op === "inspect" && <InspectView analysis={analysis} />}
      {op === "relate" && <RelateView analysis={analysis} />}
      {op === "compare" && <CompareView analysis={analysis} />}
      {op === "cluster" && <ClusterView analysis={analysis} />}
      {op === "corr_matrix" && <CorrMatrixView result={analysis.core.result as unknown as CorrMatrixResult} />}
      <InsightsPanel key={analysis.analysis_id} analysis={analysis} />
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
      .then((r) => alive && r.ok && setStored({ key, plot: r.result }))
      .catch(() => undefined); // the plot stays unavailable; the Core result above it is unaffected
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bridge, analysis.analysis_id, analysis.dataset_loaded, key]);
  // Without the open file there is nothing to show: a plot drawn before the file was closed is not kept on screen.
  return stored && stored.key === key && analysis.dataset_loaded ? stored.plot : null;
}

/** Per-axis display scale for a scatter plot. Linear by default; logarithmic only when every represented value is positive. */
function useAxisScales(domain: PlotDomain | undefined) {
  const [scales, setScales] = useState<{ x: AxisScale; y: AxisScale }>({ x: "linear", y: "linear" });
  const [reset, setReset] = useState<("x" | "y")[]>([]);
  // A log axis whose values are not all positive (a new source, a new axis) returns to linear at once, with a
  // visible explanation: state is adjusted during render, guarded so it settles after one pass.
  const bad = domain ? (["x", "y"] as const).filter((a) => scales[a] === "log10" && !domain[a].log_ok) : [];
  if (bad.length > 0) {
    setScales((cur) => ({ ...cur, ...Object.fromEntries(bad.map((a) => [a, "linear"])) }));
    setReset(bad);
  }
  const change = (axis: "x" | "y", value: AxisScale) => {
    setReset([]);
    setScales((cur) => ({ ...cur, [axis]: value }));
  };
  return { scales, change, reset };
}

function ScaleControls({ labels, domain, scales, onChange, reset }: { labels: { x: string; y: string }; domain: PlotDomain | undefined; scales: { x: AxisScale; y: AxisScale }; onChange: (axis: "x" | "y", v: AxisScale) => void; reset: ("x" | "y")[] }) {
  const { t, state } = useStudio();
  const lang = state.settings.language;
  const reason = (axis: "x" | "y") => {
    const d = domain?.[axis];
    if (!d) return t("scale.unknown");
    if (d.log_ok) return null;
    if (d.reason === "non_positive_values") return t("scale.nonPositive", { column: labels[axis], n: formatInteger(d.n_non_positive, lang) });
    if (d.reason === "non_finite") return t("scale.nonFinite", { column: labels[axis] });
    return t("scale.noValues", { column: labels[axis] });
  };
  const any = scales.x === "log10" || scales.y === "log10";
  return (
    <div className="scale-controls">
      {(["x", "y"] as const).map((axis) => {
        const why = reason(axis);
        return (
          <div key={axis} className="scale-ctl">
            <span className="faint small mono">{axis.toUpperCase()} · {labels[axis]}</span>
            <Segmented
              label={t("scale.axisLabel", { axis: axis.toUpperCase() })}
              value={scales[axis]}
              onChange={(v) => onChange(axis, v)}
              options={[
                { value: "linear", label: t("scale.linear") },
                { value: "log10", label: t("scale.log10"), disabled: why !== null, ...(why ? { hint: why } : {}) },
              ]}
            />
            {why && <span className="faint small">{why}</span>}
          </div>
        );
      })}
      {reset.length > 0 && <p className="inline-alert" role="status">{t("scale.reset", { axes: reset.map((a) => a.toUpperCase()).join(", ") })}</p>}
      {any && <p className="faint small">{t("scale.note")}</p>}
    </div>
  );
}

function PlotUnavailable({ analysis }: { analysis: AnalysisPayload }) {
  const { t } = useStudio();
  if (analysis.dataset_loaded) return <p className="faint small">{t("common.loading")}</p>;
  return <p className="faint small">{t("results.plotUnavailable")}</p>;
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
      {!analysis.dataset_loaded && <PlotUnavailable analysis={analysis} />}
    </>
  );
}

/* ------------------------------------------------------------------ relate */

function RelateView({ analysis }: { analysis: AnalysisPayload }) {
  const { t, state } = useStudio();
  const lang = state.settings.language;
  const r = analysis.core.result as unknown as RelateResult;
  const plot = usePlot(analysis);
  const axisScales = useAxisScales(plot?.kind === "scatter" ? plot.domain : undefined);
  return (
    <>
      <div className="headline">
        <span className="coef num" title={fullNumber(r.coefficient)}>{r.coefficient === null ? t("results.undefined") : formatNumber(r.coefficient, lang, 6)}</span>
        <span className="what">
          {r.method === "pearson" ? t("results.pearson") : t("results.spearman")} · {t("results.rowsUsed", { used: formatInteger(r.n_used, lang), total: formatInteger(r.n_rows_total, lang) })}
          <br />
          <span className="faint small">{t("results.notCausal")}{r.undefined ? ` · ${r.undefined.code}` : ""}</span>
        </span>
      </div>
      <Card title={`${r.x} × ${r.y}`} className="chart-card">
        {plot?.kind === "scatter" ? (
          <>
            <ScatterPlot xLabel={plot.x} yLabel={plot.y} points={plot.points.map(([x, y]) => ({ x, y }))} xScale={axisScales.scales.x} yScale={axisScales.scales.y} logSuffix={t("scale.logSuffix")} ariaLabel={`${t("results.plotDerived")} ${plot.x} / ${plot.y}${axisScales.scales.x === "log10" || axisScales.scales.y === "log10" ? `, ${t("scale.note")}` : ""}`} />
            <ScaleControls labels={{ x: plot.x, y: plot.y }} domain={plot.domain} scales={axisScales.scales} onChange={axisScales.change} reset={axisScales.reset} />
            <SampleNote plot={plot} />
          </>
        ) : (
          <PlotUnavailable analysis={analysis} />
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
  // A view-only order: the chart and the table follow it; the Core result (and its hash) is untouched.
  const [order, setOrder] = useState<GroupOrder>("name");
  const groups = useMemo(() => orderGroups(r.groups, order, lang), [r.groups, order, lang]);
  const count = r.n_groups === 1 ? t("results.oneGroup") : t("results.nGroups", { n: formatInteger(r.n_groups, lang) });
  return (
    <>
      <Card
        title={`${r.measure} · ${r.group_by}`}
        aside={
          <div className="row-gap">
            <span className="faint num">{count}</span>
            <Segmented
              label={t("results.order")}
              value={order}
              onChange={setOrder}
              options={(["name", "mean", "median", "size"] as GroupOrder[]).map((o) => ({ value: o, label: t(`results.order.${o}` as "results.order.name") }))}
            />
          </div>
        }
      >
        <RangeRows
          rows={groups.slice(0, 40).map((g) => ({ key: g.key, label: g.key, stats: g.stats, detail: `n=${g.n_valid}` }))}
          ariaLabel={`${r.measure} by ${r.group_by}: ${t("results.groupsHint")}`}
        />
        <p className="faint small">{t("results.groupsHint")} {t("results.orderNote")}</p>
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
              {groups.map((g) => (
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
  const axisScales = useAxisScales(plot?.kind === "cluster_scatter" ? plot.domain : undefined);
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
              xScale={axisScales.scales.x}
              yScale={axisScales.scales.y}
              logSuffix={t("scale.logSuffix")}
              ariaLabel={`${t("results.axes")}: ${plot.x} / ${plot.y}${axisScales.scales.x === "log10" || axisScales.scales.y === "log10" ? `, ${t("scale.note")}` : ""}`}
            />
            <Legend items={r.clusters.map((c) => ({ group: c.id, label: `${c.id + 1} · ${formatInteger(c.size, lang)}` }))} />
            <ScaleControls labels={{ x: plot.x, y: plot.y }} domain={plot.domain} scales={axisScales.scales} onChange={axisScales.change} reset={axisScales.reset} />
            <SampleNote plot={plot} />
          </>
        ) : (
          <PlotUnavailable analysis={analysis} />
        )}
        <p className="faint small pad-top">{t("results.clusterNote")}</p>
      </Card>
      <ClusterMembers analysis={analysis} />
    </>
  );
}
