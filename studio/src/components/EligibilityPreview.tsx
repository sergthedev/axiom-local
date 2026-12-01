import { useEffect, useState } from "react";
import type { ConfirmationView, EligibilityPreview as Eligibility } from "../bridge/types";
import { formatInteger } from "../lib/format";
import { useStudio } from "../state/studio";

type Loaded = { token: string; value: Eligibility | "error" };

/**
 * Exact counts of the rows (or cells) the previewed plan will use, shown inside the Guard preview before the
 * person confirms. The service computes them read-only from its own record of this preview (token, digest and
 * dataset identity), with the same eligibility rules as the Core operation. Nothing runs, no Guard state changes,
 * and a late answer for an earlier preview is ignored. If the counts are unavailable the preview and its
 * confirmation work exactly as before.
 */
export function EligibilityPreview({ view, datasetId }: { view: ConfirmationView; datasetId: string }) {
  const { bridge, state, t } = useStudio();
  const lang = state.settings.language;
  const [stored, setStored] = useState<Loaded | null>(null);
  useEffect(() => {
    let alive = true;
    bridge
      .call<Eligibility>("preview_eligibility", { dataset_id: datasetId, token: view.token, digest: view.confirmation_digest })
      .then((r) => alive && setStored({ token: view.token, value: r.ok ? r.result : "error" }))
      .catch(() => alive && setStored({ token: view.token, value: "error" }));
    return () => {
      alive = false;
    };
  }, [bridge, datasetId, view.token, view.confirmation_digest]);
  const current = stored && stored.token === view.token ? stored.value : null;
  const n = (v: number) => formatInteger(v, lang);
  let body: React.ReactNode;
  if (current === null) {
    body = <p className="faint small" role="status">{t("elig.calculating")}</p>;
  } else if (current === "error") {
    body = <p className="faint small" role="status">{t("elig.unavailable")}</p>;
  } else {
    const e = current;
    const reasonLabel = (code: string, column: string | null) => t(`elig.reason.${code}` as "elig.reason.missing_both", { column: column ?? "" });
    const reasons = e.reasons.filter((r) => r.n > 0);
    body = (
      <>
        {e.unit === "rows" && e.n_used !== undefined && e.n_excluded !== undefined && (
          <p className="elig-head num" data-testid="eligibility-counts">
            {e.n_excluded === 0
              ? t("elig.rowsNone", { used: n(e.n_used), total: n(e.n_total) })
              : t("elig.rows", { used: n(e.n_used), total: n(e.n_total), excluded: n(e.n_excluded) })}
          </p>
        )}
        {reasons.length > 0 && (
          <ul className="elig-reasons">
            {reasons.map((r) => (
              <li key={r.code}><span>{reasonLabel(r.code, r.column)}</span> <span className="num">{n(r.n)}</span></li>
            ))}
          </ul>
        )}
        {e.operation === "cluster" && e.per_column && (
          <p className="faint small num">{t("elig.perFeature", { list: e.per_column.map((c) => `${c.column} ${n(c.n_missing)}`).join(" · ") })}</p>
        )}
        {e.operation === "cluster" && e.enough_rows === false && (
          <p className="inline-alert" role="note">{t("elig.notEnough", { used: n(e.n_used ?? 0), k: e.k ?? 0 })}</p>
        )}
        {e.operation === "compare" && e.n_groups !== undefined && (
          <p className="faint small num">
            {e.n_groups === 1 ? t("results.oneGroup") : t("results.nGroups", { n: n(e.n_groups) })} · {t("elig.measure", { valid: n(e.n_measure_valid ?? 0), missing: n(e.n_measure_missing ?? 0) })}
          </p>
        )}
        {e.operation === "corr_matrix" && e.missing === "pairwise" && e.n_pair_min !== undefined && (
          <p className="elig-head num" data-testid="eligibility-counts">
            {t("elig.pairRange", { min: n(e.n_pair_min), max: n(e.n_pair_max ?? 0), total: n(e.n_total), pairs: n(e.n_pairs ?? 0) })}
          </p>
        )}
        {e.operation === "corr_matrix" && (e.n_pairs_below_minimum ?? 0) > 0 && (
          <p className="inline-alert" role="note">{t("elig.pairsBelow", { n: n(e.n_pairs_below_minimum ?? 0), min: e.minimum_n ?? 3 })}</p>
        )}
        {e.operation === "corr_matrix" && e.per_column && (
          <ul className="elig-reasons">
            {e.per_column.map((c) => (
              <li key={c.column}><span className="mono">{c.column}</span> <span className="num">{t("elig.perColumn", { valid: n(c.n_valid ?? 0), missing: n(c.n_missing) })}</span>{c.below_minimum ? <span className="faint small"> · {t("elig.belowMinimum", { min: e.minimum_n ?? 3 })}</span> : null}</li>
            ))}
          </ul>
        )}
        {e.operation === "inspect" && e.columns && (
          <ul className="elig-reasons">
            {e.columns.map((c) => (
              <li key={c.column}><span className="mono">{c.column}</span> <span className="num">{t("elig.perColumn", { valid: n(c.n_valid), missing: n(c.n_missing) })}</span></li>
            ))}
          </ul>
        )}
        <p className="faint small">{t((e.operation === "corr_matrix" ? `elig.rule.corr_matrix.${e.missing}` : `elig.rule.${e.operation}`) as "elig.rule.relate")} {e.exact ? t("elig.exact") : ""}</p>
      </>
    );
  }
  return <div className="eligibility" aria-label={t("elig.title")}>{body}</div>;
}
