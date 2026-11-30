import { useEffect, useState } from "react";
import type { DatasetColumn, Histogram } from "../bridge/types";
import { formatInteger, formatNumber } from "../lib/format";
import { formatCell } from "../lib/display";
import { useStudio } from "../state/studio";
import { HistogramBars } from "./charts";
import { KeyValue } from "./ui";

const BINS = 20;
type Loaded = { key: string; hist: Histogram | null };

/**
 * A quick profile of the selected numeric column in the Inspector, from the service's `histogram`
 * operation. The bars use the service's bin edges (a plot aid); the range shown is the *actual* smallest and
 * largest valid value the service reports, never the first and last bin edge (NumPy widens a constant column's
 * edges by half a unit). A payload without those extrema (an older service) is labelled "Bin extent" instead.
 * It is a display aid and never part of a Core result or a Passport.
 */
export function ColumnProfile({ datasetId, column, nRows }: { datasetId: string; column: DatasetColumn; nRows: number }) {
  const { bridge, state, t } = useStudio();
  const lang = state.settings.language;
  const key = `${datasetId}:${column.name}`;
  const [stored, setStored] = useState<Loaded | null>(null);
  useEffect(() => {
    if (column.kind !== "numeric") return;
    let alive = true;
    // A rejected promise or a service failure becomes a visible, actionable state; a late answer for an earlier
    // column or dataset is ignored (`alive` and the key check below).
    bridge
      .call<Histogram>("histogram", { dataset_id: datasetId, column: column.name, bins: BINS })
      .then((r) => alive && setStored({ key, hist: r.ok ? r.result : null }))
      .catch(() => alive && setStored({ key, hist: null }));
    return () => {
      alive = false;
    };
  }, [bridge, datasetId, column.name, column.kind, key]);
  if (column.kind !== "numeric") return null;
  const hist = stored && stored.key === key ? stored.hist : undefined;
  if (hist === undefined) return <p className="faint small" role="status">{t("common.loading")}</p>;
  if (hist === null) return <p className="faint small" role="status">{t("inspector.profileError")}</p>;
  const show = (v: number) => (Number.isInteger(v) ? formatCell(v, column.name, lang) : formatNumber(v, lang, 6));
  const rows: [string, React.ReactNode][] = [
    [t("inspector.valid"), <span key="v" className="num">{formatInteger(hist.n_valid, lang)} / {formatInteger(nRows, lang)}</span>],
  ];
  const hasExtrema = typeof hist.min === "number" && typeof hist.max === "number";
  let body: React.ReactNode = null;
  if (hist.n_valid === 0 || hist.unavailable === "no_valid_values") {
    body = <p className="faint small">{t("inspector.profileNone")}</p>;
  } else if (hist.constant && hasExtrema) {
    body = <p className="small">{t("inspector.profileConstant", { value: show(hist.min as number), n: formatInteger(hist.n_valid, lang) })}</p>;
    rows.push([t("inspector.range"), <span key="r" className="num">{show(hist.min as number)} – {show(hist.max as number)}</span>]);
  } else {
    if (hist.counts.length > 0) {
      const lo = hasExtrema ? (hist.min as number) : hist.edges[0]!;
      const hi = hasExtrema ? (hist.max as number) : hist.edges[hist.edges.length - 1]!;
      body = <HistogramBars edges={hist.edges} counts={hist.counts} ariaLabel={`${column.display_name}: ${t("inspector.profile")}, ${show(lo)} – ${show(hi)}`} />;
    } else if (hist.unavailable) {
      body = <p className="faint small" role="status">{t(`inspector.profileUnavailable.${hist.unavailable}` as "inspector.profileUnavailable.range_overflow")}</p>;
    }
    if (hasExtrema) {
      rows.push([t("inspector.range"), <span key="r" className="num">{show(hist.min as number)} – {show(hist.max as number)}</span>]);
    } else if (hist.edges.length > 1) {
      rows.push([t("inspector.binExtent"), <span key="r" className="num">{show(hist.edges[0]!)} – {show(hist.edges[hist.edges.length - 1]!)}</span>]);
    }
  }
  return (
    <div className="column-profile">
      <p className="field-label">{t("inspector.profile")}</p>
      {body}
      <KeyValue rows={rows} />
      <p className="faint small">{t("inspector.profileNote")}</p>
    </div>
  );
}
