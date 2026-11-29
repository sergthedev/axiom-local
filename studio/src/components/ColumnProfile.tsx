import { useEffect, useState } from "react";
import type { DatasetColumn, Histogram } from "../bridge/types";
import { formatInteger, formatNumber } from "../lib/format";
import { formatCell } from "../lib/display";
import { useStudio } from "../state/studio";
import { HistogramBars } from "./charts";
import { KeyValue } from "./ui";

const BINS = 20;

/**
 * A quick profile of the selected numeric column in the Inspector. The bins come from the service's
 * `histogram` operation (numpy over the loaded values); the range is its first and last bin edge. It is a
 * display aid, labelled as such, and never part of a Core result or a Passport.
 */
export function ColumnProfile({ datasetId, column, nRows }: { datasetId: string; column: DatasetColumn; nRows: number }) {
  const { bridge, state, t } = useStudio();
  const lang = state.settings.language;
  const key = `${datasetId}:${column.name}`;
  const [stored, setStored] = useState<{ key: string; hist: Histogram | null } | null>(null);
  useEffect(() => {
    if (column.kind !== "numeric") return;
    let alive = true;
    void bridge.call<Histogram>("histogram", { dataset_id: datasetId, column: column.name, bins: BINS }).then((r) => {
      if (alive) setStored({ key, hist: r.ok ? r.result : null });
    });
    return () => {
      alive = false;
    };
  }, [bridge, datasetId, column.name, column.kind, key]);
  if (column.kind !== "numeric") return null;
  const hist = stored && stored.key === key ? stored.hist : undefined;
  if (hist === undefined) return <p className="faint small" role="status">{t("common.loading")}</p>;
  if (hist === null) return null;
  if (hist.n_valid === 0 || hist.counts.length === 0) return <p className="faint small">{t("inspector.profileNone")}</p>;
  const lo = hist.edges[0]!;
  const hi = hist.edges[hist.edges.length - 1]!;
  const show = (v: number) => (Number.isInteger(v) ? formatCell(v, column.name, lang) : formatNumber(v, lang, 6));
  return (
    <div className="column-profile">
      <p className="field-label">{t("inspector.profile")}</p>
      <HistogramBars edges={hist.edges} counts={hist.counts} ariaLabel={`${column.display_name}: ${t("inspector.profile")}, ${show(lo)} – ${show(hi)}`} />
      <KeyValue rows={[
        [t("inspector.valid"), <span key="v" className="num">{formatInteger(hist.n_valid, lang)} / {formatInteger(nRows, lang)}</span>],
        [t("inspector.range"), <span key="r" className="num">{show(lo)} – {show(hi)}</span>],
      ]} />
      <p className="faint small">{t("inspector.profileNote")}</p>
    </div>
  );
}
