import { ChevronLeft, ChevronRight, FileUp, FlaskConical, Table2, TriangleAlert } from "lucide-react";
import { useEffect, useState } from "react";
import type { ColumnKind, DatasetSummary, PreviewRows, Probe } from "../bridge/types";
import { Badge, Button, Card, EmptyState, Field, Hash, IconButton, KeyValue, Segmented } from "../components/ui";
import { formatBytes, formatInteger, fullNumber, formatNumber } from "../lib/format";
import { maybeTranslate } from "../i18n";
import { useStudio } from "../state/studio";

const PAGE = 100;

export function DatasetScreen() {
  const { state } = useStudio();
  const active = state.datasets.find((d) => d.dataset_id === state.activeId) ?? null;
  if (state.draft) return <ImportReview />;
  if (!active) return <NoDataset />;
  return <Explorer key={active.dataset_id} dataset={active} />;
}

function NoDataset() {
  const { t, openCsv, openSample, state, bridge } = useStudio();
  const off = state.engine !== "ready" || bridge.kind === "none";
  return (
    <div className="screen">
      <EmptyState
        icon={<Table2 size={22} />}
        title={t("dataset.none")}
        hint={t("dataset.noneHint")}
        action={
          <div className="row-gap">
            <Button variant="primary" icon={<FileUp size={15} aria-hidden />} disabled={off} onClick={() => void openCsv()}>
              {t("welcome.open")}
            </Button>
            <Button icon={<FlaskConical size={15} aria-hidden />} disabled={off} onClick={() => void openSample()}>
              {t("welcome.sample")}
            </Button>
          </div>
        }
      />
    </div>
  );
}

/* ------------------------------------------------------------------ explicit schema review */

function ImportReview() {
  const { state, t, updateDraft, cancelImport, confirmImport, bridge } = useStudio();
  const lang = state.settings.language;
  const draft = state.draft!;
  const probe: Probe = draft.probe;
  const needs = new Set(probe.needs_choice);
  const decimalCommaBlocked = draft.delimiter !== ";";
  const blocked = needs.size > 0 || !!probe.header_error || !draft.delimiter || !draft.decimal;
  return (
    <div className="screen">
      <div className="screen-head">
        <div>
          <p className="eyebrow">{t("nav.dataset")}</p>
          <h1>{t("import.title")}</h1>
          <p className="lede">{t("import.lede")}</p>
        </div>
      </div>

      <Card title={probe.name} aside={<span className="faint num">{formatBytes(probe.file_size, lang)}</span>} className="import-settings">
        <div className="settings-grid">
          <Field label={t("import.encoding")} hint={t("import.otherEncoding")}>
            <div>
              <Segmented
                label={t("import.encoding")}
                value={probe.encoding}
                onChange={() => undefined}
                options={[
                  { value: "utf-8", label: t("import.utf8"), disabled: probe.encoding !== "utf-8" },
                  { value: "utf-8-sig", label: t("import.utf8sig"), disabled: probe.encoding !== "utf-8-sig" },
                ]}
              />
            </div>
          </Field>
          <Field label={t("import.delimiter")} error={needs.has("delimiter") ? t("import.chooseDelimiter") : undefined}>
            <div className={needs.has("delimiter") ? "needs-choice" : undefined}>
              <Segmented
                label={t("import.delimiter")}
                value={draft.delimiter}
                onChange={(v) => void updateDraft({ delimiter: v })}
                options={[
                  { value: ",", label: t("import.comma") },
                  { value: ";", label: t("import.semicolon") },
                ]}
              />
            </div>
          </Field>
          <Field label={t("import.decimal")} error={needs.has("decimal") ? t("import.chooseDecimal") : undefined}>
            <div className={needs.has("decimal") ? "needs-choice" : undefined}>
              <Segmented
                label={t("import.decimal")}
                value={draft.decimal}
                onChange={(v) => void updateDraft({ decimal: v })}
                options={[
                  { value: ".", label: t("import.dot") },
                  { value: ",", label: t("import.decimalComma"), disabled: decimalCommaBlocked, hint: decimalCommaBlocked ? t("import.decimalCommaNeedsSemicolon") : undefined },
                ]}
              />
            </div>
          </Field>
        </div>

        {probe.header_error && (
          <p className="inline-alert" role="alert">
            <TriangleAlert size={14} aria-hidden /> {t("import.headerError")}: <span className="mono">{probe.header_error.code}</span>
          </p>
        )}
        {probe.notes.length > 0 && (
          <ul className="notes">
            {probe.notes.map((n, i) => (
              <li key={i}>
                <Badge tone={n.code.startsWith("ambiguous") || n.code.startsWith("no_") || n.code.includes("unverified") ? "warning" : "info"}>
                  {maybeTranslate(lang, `import.note.${n.code}`, { n: String(n.bytes ?? "") }) ?? n.code}
                </Badge>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card title={t("import.columns")} aside={<span className="faint">{t("import.sampleCount", { n: formatInteger(probe.sample_records, lang) })}</span>}>
        <div className="table-wrap">
          <table className="table" aria-busy={draft.busy || undefined}>
            <thead>
              <tr>
                <th>{t("import.colName")}</th>
                <th>{t("import.colType")}</th>
                <th>{t("import.colExamples")}</th>
                <th className="r">{t("import.colEmpty")}</th>
              </tr>
            </thead>
            <tbody>
              {probe.columns.map((c) => {
                const kind: ColumnKind = draft.kinds[c.name] ?? c.proposed_kind;
                return (
                  <tr key={c.index}>
                    <td className="mono">{c.name}</td>
                    <td>
                      <Segmented
                        label={`${c.name}: ${t("import.colType")}`}
                        value={kind}
                        onChange={(v) => void updateDraft({ kind: [c.name, v] })}
                        options={[
                          { value: "numeric", label: t("import.numeric") },
                          { value: "text", label: t("import.text") },
                        ]}
                      />
                      {c.caution && <div className="faint small">{maybeTranslate(lang, `import.caution.${c.caution}`) ?? c.caution}</div>}
                    </td>
                    <td className="mono examples">{c.examples.join("  ·  ")}</td>
                    <td className="r num">{c.n_empty}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {probe.sample_truncated && <p className="faint small pad-top">{t("import.sampleOnly", { n: formatInteger(probe.sample_records, lang) })}</p>}
      </Card>

      <div className="action-bar">
        {blocked && <span className="muted">{t("import.needsChoice")}</span>}
        <span className="grow" />
        <Button variant="ghost" onClick={cancelImport} disabled={draft.busy}>
          {t("import.cancel")}
        </Button>
        <Button variant="primary" busy={draft.busy} disabled={blocked || bridge.kind === "none"} onClick={() => void confirmImport()}>
          {draft.busy ? t("import.loading") : t("import.confirm")}
        </Button>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ explorer */

function Explorer({ dataset }: { dataset: DatasetSummary }) {
  const { state, t, go, closeDataset, selectColumn, bridge } = useStudio();
  const lang = state.settings.language;
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<PreviewRows | null>(null);

  useEffect(() => {
    let alive = true;
    void bridge
      .call<PreviewRows>("preview_rows", { dataset_id: dataset.dataset_id, offset, limit: PAGE })
      .then((r) => alive && r.ok && setPage(r.result));
    return () => {
      alive = false;
    };
  }, [bridge, dataset.dataset_id, offset]);

  const from = page ? page.first_ordinal : 1;
  const to = page ? page.first_ordinal + page.rows.length - 1 : 0;
  return (
    <div className="screen explorer">
      <div className="screen-head">
        <div>
          <p className="eyebrow">{t("nav.dataset")}</p>
          <h1 className="selectable">{dataset.name}</h1>
          <p className="lede">{t("dataset.sourceUntouched")}</p>
        </div>
        <div className="row-gap">
          <Button variant="ghost" onClick={() => void closeDataset(dataset.dataset_id)}>
            {t("dataset.close")}
          </Button>
          <Button variant="primary" onClick={() => go("builder")}>
            {t("dataset.analyse")}
          </Button>
        </div>
      </div>

      <div className="stat-strip">
        <div className="stat"><span className="stat-n num">{formatInteger(dataset.n_rows, lang)}</span><span className="stat-l">{t("dataset.rows")}</span></div>
        <div className="stat"><span className="stat-n num">{formatInteger(dataset.n_columns, lang)}</span><span className="stat-l">{t("dataset.columns")}</span></div>
        <div className="stat"><span className="stat-n num">{formatBytes(dataset.n_bytes, lang)}</span><span className="stat-l">{t("dataset.size")}</span></div>
        <div className="stat"><span className="stat-n num">{formatInteger(dataset.columns.reduce((a, c) => a + c.n_missing, 0), lang)}</span><span className="stat-l">{t("dataset.missing")}</span></div>
      </div>

      {dataset.collisions.length > 0 && (
        <p className="inline-alert" role="status"><TriangleAlert size={14} aria-hidden /> {t("dataset.collisions")}</p>
      )}

      <div className="grid-explorer">
        <Card title={t("dataset.schema")}>
          <div className="table-wrap">
            <table className="table table-compact">
              <thead>
                <tr><th>{t("import.colName")}</th><th>{t("import.colType")}</th><th className="r">{t("dataset.missing")}</th></tr>
              </thead>
              <tbody>
                {dataset.columns.map((c) => (
                  <tr key={c.id} className={`clickable ${state.selectedColumn === c.name ? "selected" : ""}`} onClick={() => selectColumn(c.name)}>
                    <td>
                      <button type="button" className="row-button mono" onClick={() => selectColumn(c.name)} aria-pressed={state.selectedColumn === c.name}>
                        {c.display_name}
                      </button>
                    </td>
                    <td><Badge tone="neutral" icon={<span className="kind-dot" data-kind={c.kind} aria-hidden />}>{c.kind === "numeric" ? t("import.numeric") : t("import.text")}</Badge></td>
                    <td className="r num">
                      {c.n_missing > 0 ? (
                        <span className="missing-cell">
                          <span className="missing-bar" aria-hidden><span style={{ width: `${Math.max(3, (c.n_missing / Math.max(1, dataset.n_rows)) * 100)}%` }} /></span>
                          {c.n_missing}
                        </span>
                      ) : (
                        <span className="faint">0</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="faint small pad-top">{t("dataset.blank", { n: dataset.n_blank_lines, m: dataset.n_all_empty_records })}</p>
        </Card>

        <Card title={t("dataset.identity")}>
          <KeyValue
            rows={[
              [t("dataset.rawHash"), <Hash key="a" value={dataset.raw_sha256} label={t("dataset.rawHash")} />],
              [t("dataset.logicalHash"), <Hash key="b" value={dataset.dataset_sha256} label={t("dataset.logicalHash")} />],
              [t("dataset.schemaHash"), <Hash key="c" value={dataset.schema_sha256} label={t("dataset.schemaHash")} />],
              [t("dataset.readAs"), <span key="d" className="mono">{dataset.profile.encoding} · {dataset.profile.delimiter === "," ? t("import.comma") : t("import.semicolon")} · {dataset.profile.decimal === "." ? t("import.dot") : t("import.decimalComma")}</span>],
            ]}
          />
          <p className="faint small pad-top">{t("dataset.switchNote")}</p>
        </Card>
      </div>

      <Card
        title={t("dataset.preview")}
        aside={
          <div className="pager">
            <span className="faint num">{page ? t("dataset.page", { from: formatInteger(from, lang), to: formatInteger(to, lang), total: formatInteger(dataset.n_rows, lang) }) : t("common.loading")}</span>
            <IconButton label={t("dataset.prev")} icon={<ChevronLeft size={15} aria-hidden />} disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))} />
            <IconButton label={t("dataset.next")} icon={<ChevronRight size={15} aria-hidden />} disabled={offset + PAGE >= dataset.n_rows} onClick={() => setOffset(offset + PAGE)} />
          </div>
        }
      >
        <div className="table-wrap preview-wrap" tabIndex={0} aria-label={t("dataset.preview")}>
          <table className="table table-compact preview">
            <thead>
              <tr>
                <th className="r ord">#</th>
                {dataset.columns.map((c) => (
                  <th key={c.id} className={c.kind === "numeric" ? "r" : undefined}>{c.display_name}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {page?.rows.map((row, i) => (
                <tr key={page.first_ordinal + i}>
                  <td className="r ord faint num">{page.first_ordinal + i}</td>
                  {row.map((cell, j) => {
                    const col = dataset.columns[j]!;
                    return (
                      <td key={j} className={col.kind === "numeric" ? "r num" : undefined} title={typeof cell === "number" ? fullNumber(cell) : undefined}>
                        {cell === null ? <span className="faint" aria-label={t("results.missing")}>·</span> : typeof cell === "number" ? formatNumber(cell, lang, 10) : cell}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="faint small pad-top">{t("dataset.valuesAsParsed")}</p>
      </Card>
    </div>
  );
}
