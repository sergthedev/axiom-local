import { useMemo, useState } from "react";
import type { CorrMatrixResult } from "../bridge/types";
import { formatInteger, formatNumber, fullNumber } from "../lib/format";
import { maybeTranslate } from "../i18n";
import { Card } from "./ui";
import { useStudio } from "../state/studio";

/**
 * Correlation matrix view (Issue #34): an accessible heat-map table in the selected column order and a sortable
 * pair table. Every number is the Core's stored value; the colour is a display aid on a fixed diverging scale
 * [-1, 1] (no rescaling to the observed range), and an undefined cell is drawn apart from every value, never as 0.
 */

/** Share of the accent colour for a coefficient: |r| on the fixed scale [-1, 1]. */
export function cellTone(value: number | null): { sign: "pos" | "neg" | "zero" | "null"; strength: number } {
  if (value === null) return { sign: "null", strength: 0 };
  const strength = Math.min(1, Math.abs(value));
  return { sign: value > 0 ? "pos" : value < 0 ? "neg" : "zero", strength };
}

export interface MatrixPair {
  i: number;
  j: number;
  x: string;
  y: string;
  value: number | null;
  n: number;
  reason: string | null;
}

/** Off-diagonal pairs (i < j) in the original column order. */
export function matrixPairs(r: CorrMatrixResult): MatrixPair[] {
  const out: MatrixPair[] = [];
  for (let i = 0; i < r.columns.length; i++)
    for (let j = i + 1; j < r.columns.length; j++)
      out.push({ i, j, x: r.columns[i]!, y: r.columns[j]!, value: r.coefficients[i]![j]!, n: r.n[i]![j]!, reason: r.undefined[i]![j]?.code ?? null });
  return out;
}

export type PairOrder = "abs_desc" | "value_desc" | "value_asc" | "n_asc" | "original";

/** Stable sort; undefined pairs always last (they have no value to rank). */
export function sortPairs(pairs: MatrixPair[], order: PairOrder): MatrixPair[] {
  if (order === "original") return [...pairs];
  const key = (p: MatrixPair): number =>
    order === "n_asc" ? p.n : order === "abs_desc" ? -Math.abs(p.value!) : order === "value_desc" ? -p.value! : p.value!;
  return [...pairs].sort((a, b) => {
    if (order !== "n_asc" && (a.value === null) !== (b.value === null)) return a.value === null ? 1 : -1;
    if (order !== "n_asc" && a.value === null) return 0;
    return key(a) - key(b);
  });
}

export function CorrMatrixView({ result }: { result: CorrMatrixResult }) {
  const { t, state } = useStudio();
  const lang = state.settings.language;
  const r = result;
  const [order, setOrder] = useState<PairOrder>("abs_desc");
  const pairs = useMemo(() => matrixPairs(r), [r]);
  const sorted = useMemo(() => sortPairs(pairs, order), [pairs, order]);
  const reason = (code: string | null) => (code ? (maybeTranslate(lang, `cm.reason.${code}`) ?? code) : "");
  const methodLabel = r.method === "pearson" ? t("results.pearson") : t("results.spearman");
  const nOff = pairs.map((p) => p.n);
  const psd = r.psd_diagnostic;
  const cellLabel = (i: number, j: number) => {
    const v = r.coefficients[i]![j]!;
    const u = r.undefined[i]![j];
    const n = formatInteger(r.n[i]![j]!, lang);
    return v === null
      ? t("cm.cellUndefined", { x: r.columns[i]!, y: r.columns[j]!, reason: reason(u?.code ?? null), n })
      : t("cm.cellValue", { x: r.columns[i]!, y: r.columns[j]!, value: formatNumber(v, lang, 6), n });
  };
  const ordering: { value: PairOrder; label: string }[] = [
    { value: "abs_desc", label: t("cm.sort.abs") },
    { value: "value_desc", label: t("cm.sort.desc") },
    { value: "value_asc", label: t("cm.sort.asc") },
    { value: "n_asc", label: t("cm.sort.n") },
    { value: "original", label: t("cm.sort.original") },
  ];
  return (
    <>
      <div className="headline">
        <span className="what">
          {methodLabel} · {t(r.missing === "pairwise" ? "cm.pairwise" : "cm.listwise")} · {t("cm.columns", { n: r.columns.length })}
          <br />
          <span className="faint small">
            {r.listwise
              ? t("cm.listwiseRows", { used: formatInteger(r.listwise.n_used, lang), total: formatInteger(r.n_rows_total, lang), excluded: formatInteger(r.listwise.n_excluded, lang) })
              : nOff.length
                ? t("cm.pairwiseRows", { min: formatInteger(Math.min(...nOff), lang), max: formatInteger(Math.max(...nOff), lang), total: formatInteger(r.n_rows_total, lang) })
                : ""}
            {" · "}
            {t("cm.notCausal")}
          </span>
        </span>
      </div>

      <Card title={t("cm.heatTitle")} className="cm-card">
        <div className="cm-scroll">
          <table className="cm-heat">
            <caption className="faint small">{t("cm.caption")}</caption>
            <thead>
              <tr>
                <td aria-hidden />
                {r.columns.map((c) => (
                  <th key={c} scope="col" className="mono"><span className="cm-colhead" title={c}>{c}</span></th>
                ))}
              </tr>
            </thead>
            <tbody>
              {r.columns.map((rowName, i) => (
                <tr key={rowName}>
                  <th scope="row" className="mono" title={rowName}>{rowName}</th>
                  {r.columns.map((colName, j) => {
                    const v = r.coefficients[i]![j]!;
                    const tone = cellTone(v);
                    const label = cellLabel(i, j);
                    return (
                      <td
                        key={colName}
                        className={`cm-cell cm-${tone.sign}${i === j ? " cm-diag" : ""}${tone.strength >= 0.6 ? " cm-strong" : ""}`}
                        style={tone.sign === "pos" || tone.sign === "neg" ? ({ "--cm-a": `${Math.round(tone.strength * 100)}%` } as React.CSSProperties) : undefined}
                        title={`${label}${v !== null ? ` (${fullNumber(v)})` : ""}`}
                        aria-label={label}
                        data-n={r.n[i]![j]}
                      >
                        <span className="num">{v === null ? "—" : formatNumber(v, lang, 3)}</span>
                        <span className="cm-n num" aria-hidden>{formatInteger(r.n[i]![j]!, lang)}</span>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="cm-legend" aria-label={t("cm.legend")}>
          <span className="num">−1</span>
          <span className="cm-ramp" aria-hidden />
          <span className="num">+1</span>
          <span className="cm-swatch cm-null" aria-hidden />
          <span className="faint small">{t("cm.legendNull")}</span>
          <span className="faint small">{t("cm.legendN")}</span>
        </div>
      </Card>

      <Card
        title={t("cm.pairsTitle", { n: pairs.length })}
        className="cm-card"
        aside={
          <label className="faint small">
            {t("cm.sort")}{" "}
            <select className="input select cm-sort" value={order} onChange={(e) => setOrder(e.target.value as PairOrder)}>
              {ordering.map((o) => (
                <option key={o.value} value={o.value}>{o.label}</option>
              ))}
            </select>
          </label>
        }
      >
        <div className="table-wrap cm-scroll">
          <table className="table table-compact cm-pairs">
            <thead>
              <tr>
                <th scope="col">{t("cm.pair")}</th>
                <th scope="col" className="r" aria-sort={order === "value_desc" ? "descending" : order === "value_asc" ? "ascending" : "none"}>{methodLabel}</th>
                <th scope="col" className="r" aria-sort={order === "n_asc" ? "ascending" : "none"}>{t("cm.n")}</th>
                <th scope="col">{t("cm.status")}</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((p) => (
                <tr key={`${p.i}-${p.j}`}>
                  <td className="mono selectable">{p.x} × {p.y}</td>
                  <td className="r num" title={fullNumber(p.value)}>{p.value === null ? "—" : formatNumber(p.value, lang, 6)}</td>
                  <td className="r num">{formatInteger(p.n, lang)}</td>
                  <td className={p.value === null ? "faint" : ""}>{p.value === null ? reason(p.reason) : t("cm.defined")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="faint small pad-top">{t("cm.pairsNote")}</p>
      </Card>

      <Card title={t("cm.diagTitle")} className="cm-card">
        <p className="small">
          {psd.status === "computed"
            ? t(`cm.psd.${psd.classification!}` as "cm.psd.inconclusive_within_tolerance", { value: fullNumber(psd.min_eigenvalue), tol: fullNumber(psd.tolerance) })
            : (maybeTranslate(lang, `cm.psdNot.${psd.reason}`) ?? psd.reason)}
        </p>
        <ul className="faint small cm-percol">
          {r.per_column.map((c) => (
            <li key={c.name}><span className="mono">{c.name}</span>: {t("elig.perColumn", { valid: formatInteger(c.n_valid, lang), missing: formatInteger(c.n_missing, lang) })}</li>
          ))}
        </ul>
      </Card>
    </>
  );
}
