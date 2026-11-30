import { ChevronLeft, ChevronRight, FolderOpen, Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import type { AnalysisPayload, ClusterMembers as Members, ClusterResult } from "../bridge/types";
import { Badge, Button, Card, Segmented } from "./ui";
import { formatInteger, formatNumber } from "../lib/format";
import { useStudio } from "../state/studio";

const PAGE = 25;
const NAME_LIKE = /^(name|province|city|il|sehir|şehir|ad|isim|label|title|country|region|district|ilce|ilçe)$/i;
type Loaded = { key: string; value: Members | null };

/**
 * Which source row is in which cluster. Every assignment comes from the Core result (`eligible_row_ordinals` and
 * `assignments`); the service validates it and, when the exact file is open, joins an identifying column and the
 * feature values. Search, cluster filter and paging only change what is listed. Nothing is re-fitted, and rows the
 * Core left out are listed apart, never in a cluster.
 */
export function ClusterMembers({ analysis }: { analysis: AnalysisPayload }) {
  const { bridge, state, t, openMatchingFile } = useStudio();
  const lang = state.settings.language;
  const r = analysis.core.result as unknown as ClusterResult;
  const textColumns = useMemo(() => analysis.core.inputs.columns.filter((c) => c.kind === "text").map((c) => c.name), [analysis.core.inputs.columns]);
  const loaded = analysis.dataset_loaded !== null;
  const [scope, setScope] = useState<"members" | "excluded">("members");
  const [cluster, setCluster] = useState<number | null>(null);
  // A suggestion only (the person can change or clear it): a text column that is named like a label, else the first text column.
  const [labelColumn, setLabelColumn] = useState<string>(textColumns.find((c) => NAME_LIKE.test(c)) ?? textColumns[0] ?? "");
  const [queryInput, setQueryInput] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setQuery(queryInput.trim());
      setOffset(0);
    }, 250);
    return () => window.clearTimeout(timer);
  }, [queryInput]);

  const label = loaded && labelColumn ? labelColumn : null;
  const key = JSON.stringify([analysis.analysis_id, analysis.dataset_loaded, scope, cluster, label, query, offset]);
  const [stored, setStored] = useState<Loaded | null>(null);
  useEffect(() => {
    let alive = true;
    const params: Record<string, unknown> = { analysis_id: analysis.analysis_id, scope, offset, limit: PAGE };
    if (scope === "members" && cluster !== null) params.cluster = cluster;
    if (label) params.label_column = label;
    if (query) params.query = query;
    bridge
      .call<Members>("cluster_members", params)
      .then((reply) => alive && setStored({ key, value: reply.ok ? reply.result : null }))
      .catch(() => alive && setStored({ key, value: null }));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bridge, key]);
  const page = stored && stored.key === key ? stored.value : undefined;
  const n = (v: number) => formatInteger(v, lang);
  const change = <T,>(set: (v: T) => void) => (v: T) => {
    set(v);
    setOffset(0);
  };
  const from = page && page.rows.length ? page.offset + 1 : 0;
  const to = page ? page.offset + page.rows.length : 0;

  return (
    <Card
      title={t("members.title")}
      aside={
        <Segmented
          label={t("members.title")}
          value={scope}
          onChange={change(setScope)}
          options={[
            { value: "members", label: `${t("members.scope.members")} · ${n(r.n_eligible)}` },
            { value: "excluded", label: `${t("members.scope.excluded")} · ${n(r.n_excluded)}` },
          ]}
        />
      }
      className="members-card"
    >
      <p className="faint small">{t("members.lede")}</p>
      {!loaded && (
        <div className="inline-alert" role="note">
          <span>{t("members.needFile")}</span>
          <Button size="sm" icon={<FolderOpen size={14} aria-hidden />} onClick={() => void openMatchingFile(analysis.analysis_id)}>{t("members.openFile")}</Button>
        </div>
      )}
      <div className="members-controls">
        {scope === "members" && (
          <div className="chip-row" role="group" aria-label={t("members.cluster")}>
            <button type="button" className={`chip ${cluster === null ? "on" : ""}`} aria-pressed={cluster === null} onClick={() => change(setCluster)(null)}>{t("members.all")}</button>
            {r.clusters.map((c) => (
              <button key={c.id} type="button" className={`chip ${cluster === c.id ? "on" : ""}`} aria-pressed={cluster === c.id} onClick={() => change(setCluster)(c.id)}>
                <span className="cluster-dot" style={{ background: `var(--series-${(c.id % 8) + 1})` }} aria-hidden /> {c.id + 1} · {n(c.size)}
              </button>
            ))}
          </div>
        )}
        {loaded && (
          <label className="members-field">
            <span className="faint small">{t("members.label")}</span>
            <select className="input select input-sm" value={labelColumn} onChange={(e) => change(setLabelColumn)(e.target.value)}>
              <option value="">{t("members.noLabel")}</option>
              {(page?.columns ?? analysis.core.inputs.columns).map((c) => <option key={c.name} value={c.name}>{c.name}</option>)}
            </select>
          </label>
        )}
        <label className="members-field members-search">
          <Search size={14} aria-hidden />
          <input className="input input-sm" type="search" value={queryInput} placeholder={t("members.search")} aria-label={t("members.search")} onChange={(e) => setQueryInput(e.target.value)} />
        </label>
      </div>
      {page === undefined ? (
        <p className="faint small" role="status">{t("common.loading")}</p>
      ) : page === null ? (
        <p className="inline-alert" role="alert">{t("members.error")}</p>
      ) : (
        <>
          <div className="table-wrap">
            <table className="table table-compact">
              <thead>
                <tr>
                  <th className="r">{t("members.row")}</th>
                  {page.label_column && <th>{page.label_column}</th>}
                  <th>{t("members.cluster")}</th>
                  {page.dataset_loaded && page.features.map((f) => <th key={f} className="r mono">{f}</th>)}
                </tr>
              </thead>
              <tbody>
                {page.rows.map((row) => (
                  <tr key={row.ordinal}>
                    <td className="r num">{n(row.ordinal)}</td>
                    {page.label_column && <td className="selectable">{row.label === null || row.label === undefined || row.label === "" ? <span className="faint">—</span> : typeof row.label === "number" ? formatNumber(row.label, lang, 10) : row.label}</td>}
                    <td>
                      {row.cluster === null ? (
                        <span className="faint">—</span>
                      ) : (
                        <Badge tone="neutral" icon={<span className="cluster-dot" style={{ background: `var(--series-${(row.cluster % 8) + 1})` }} aria-hidden />}>{row.cluster + 1}</Badge>
                      )}
                    </td>
                    {page.dataset_loaded && page.features.map((f) => {
                      const v = row.features?.[f];
                      return <td key={f} className="r num">{v === null || v === undefined ? <span className="faint">—</span> : formatNumber(v, lang, 6)}</td>;
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
            {page.rows.length === 0 && <p className="faint small pad-top">{t("members.noMatches")}</p>}
          </div>
          <div className="members-foot">
            <span className="faint small num">{page.total_matching === 0 ? "" : t("members.showing", { from: n(from), to: n(to), total: n(page.total_matching) })}</span>
            <div className="row-gap">
              <Button size="sm" icon={<ChevronLeft size={14} aria-hidden />} disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>{t("members.prev")}</Button>
              <Button size="sm" disabled={to >= page.total_matching} onClick={() => setOffset(offset + PAGE)}>{t("members.next")} <ChevronRight size={14} aria-hidden /></Button>
            </div>
          </div>
          <p className="faint small">
            {[
              t("members.counts", { eligible: n(page.n_eligible), excluded: n(page.n_excluded) }),
              scope === "excluded" ? t("members.excludedNote") : "",
              t("members.duplicateNote"),
              t("members.viewOnly"),
            ].filter(Boolean).join(" ")}
          </p>
        </>
      )}
    </Card>
  );
}
