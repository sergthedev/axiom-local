import { ChevronLeft, ChevronRight, FileUp, FlaskConical, Hash as HashIcon, Search, ShieldCheck, Table2, Type as TypeIcon, TriangleAlert } from "lucide-react";
import { useEffect, useState } from "react";
import type { ColumnKind, DatasetSummary, PreviewRows, Probe } from "../bridge/types";
import { Badge, Button, EmptyState, Field, Hash, IconButton, Segmented } from "../components/ui";
import { formatBytes, formatInteger, fullNumber, shortHash } from "../lib/format";
import { formatCell } from "../lib/display";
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

/* ------------------------------------------------------------------ explicit schema review (a sheet) */

function ImportReview() {
  const { state, t, updateDraft, cancelImport, confirmImport, bridge } = useStudio();
  const lang = state.settings.language;
  const draft = state.draft!;
  const probe: Probe = draft.probe;
  const needs = new Set(probe.needs_choice);
  const decimalCommaBlocked = draft.delimiter !== ";";
  const blocked = needs.size > 0 || !!probe.header_error || !draft.delimiter || !draft.decimal;
  const err = draft.error;
  const errColumn = typeof err?.details.column === "string" ? err.details.column : null;
  const errRow = typeof err?.details.record_ordinal === "number" ? err.details.record_ordinal : null;
  const linking = !!draft.linkAnalysisId;
  const mismatch = linking && err?.code === "dataset_mismatch" ? (err.details as { raw_matches?: boolean; logical_matches?: boolean }) : null;
  const mismatchKey = mismatch ? (mismatch.raw_matches ? "link.mismatch.reading" : mismatch.logical_matches ? "link.mismatch.bytes" : "link.mismatch.other") : null;
  return (
    <div className="screen">
      <div className="sheet">
        <div className="sheet-head">
          <div>
            <h2 className="selectable">{probe.name}</h2>
            <p className="muted small">{formatBytes(probe.file_size, lang)} · {t("import.lede")}</p>
          </div>
          <span className="faint small">{t("import.sampleCount", { n: formatInteger(probe.sample_records, lang) })}</span>
        </div>

        {linking && <p className="inline-alert" role="note"><ShieldCheck size={14} aria-hidden /> <span>{t("link.banner")}</span></p>}
        {mismatchKey && <p className="inline-alert bad" role="alert"><TriangleAlert size={14} aria-hidden /> <span>{t(mismatchKey as "link.mismatch.other")}</span></p>}

        <div className="format-row">
          <Field label={t("import.encoding")}>
            <div>
              <Segmented label={t("import.encoding")} value={probe.encoding} onChange={() => undefined}
                options={[{ value: "utf-8", label: t("import.utf8"), disabled: probe.encoding !== "utf-8", hint: t("import.otherEncoding") }, { value: "utf-8-sig", label: t("import.utf8sig"), disabled: probe.encoding !== "utf-8-sig", hint: t("import.otherEncoding") }]} />
            </div>
          </Field>
          <Field label={t("import.delimiter")} error={needs.has("delimiter") ? t("import.chooseDelimiter") : undefined}>
            <div className={needs.has("delimiter") ? "needs-choice" : undefined}>
              <Segmented label={t("import.delimiter")} value={draft.delimiter} onChange={(v) => void updateDraft({ delimiter: v })}
                options={[{ value: ",", label: t("import.comma") }, { value: ";", label: t("import.semicolon") }]} />
            </div>
          </Field>
          <Field label={t("import.decimal")} error={needs.has("decimal") ? t("import.chooseDecimal") : undefined}>
            <div className={needs.has("decimal") ? "needs-choice" : undefined}>
              <Segmented label={t("import.decimal")} value={draft.decimal} onChange={(v) => void updateDraft({ decimal: v })}
                options={[{ value: ".", label: t("import.dot") }, { value: ",", label: t("import.decimalComma"), disabled: decimalCommaBlocked, hint: decimalCommaBlocked ? t("import.decimalCommaNeedsSemicolon") : undefined }]} />
            </div>
          </Field>
        </div>

        {probe.header_error && (
          <p className="inline-alert bad" role="alert"><TriangleAlert size={14} aria-hidden /> {t("import.headerError")}: <span className="mono">{probe.header_error.code}</span></p>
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

        <p className="step-title">{t("import.preview")}</p>
        <div className="table-wrap" tabIndex={0} aria-label={t("import.preview")}>
          <table className="table table-compact preview-table" aria-busy={draft.busy || undefined}>
            <thead>
              <tr>
                <th className="r ord">#</th>
                {probe.columns.map((c) => {
                  const kind: ColumnKind = draft.kinds[c.name] ?? c.proposed_kind;
                  const bad = errColumn === c.name;
                  return (
                    <th key={c.index} className={bad ? "bad-col" : undefined}>
                      <div className={`col-head ${bad ? "has-error" : ""}`}>
                        <span className="name">{c.name}</span>
                        <Segmented label={`${c.name}: ${t("import.colType")}`} value={kind} onChange={(v) => void updateDraft({ kind: [c.name, v] })}
                          options={[{ value: "numeric", label: t("import.numeric") }, { value: "text", label: t("import.text") }]} />
                        {bad && <span className="col-error" role="alert">{errRow !== null ? `${t("import.errorAt", { row: errRow })}: ` : ""}{maybeTranslate(lang, `err.${err!.code}`) ?? err!.message}. {t("import.fixColumn")}</span>}
                        {!bad && c.caution && <span className="faint small" style={{ fontWeight: 400, whiteSpace: "normal" }}>{maybeTranslate(lang, `import.caution.${c.caution}`) ?? c.caution}</span>}
                      </div>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody>
              {probe.sample_rows.map((row, i) => (
                <tr key={i}>
                  <td className="r ord faint num">{i + 1}</td>
                  {probe.columns.map((c, j) => {
                    const cell = row[j] ?? "";
                    const bad = errColumn === c.name;
                    return <td key={j} className={`mono ${bad ? "bad-col" : ""} ${bad && errRow === i + 1 ? "mark-cell" : ""}`}>{cell === "" ? <span className="faint">·</span> : cell}</td>;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {probe.sample_truncated && <p className="faint small pad-top">{t("import.sampleOnly", { n: formatInteger(probe.sample_records, lang) })}</p>}

        <div className="action-row">
          {blocked && <span className="muted">{t("import.needsChoice")}</span>}
          <span className="grow" />
          <Button variant="ghost" onClick={cancelImport} disabled={draft.busy}>{t("import.cancel")}</Button>
          <Button variant="primary" busy={draft.busy} disabled={blocked || bridge.kind === "none"} onClick={() => void confirmImport()}>
            {draft.busy ? t("import.loading") : linking ? t("link.confirm") : t("import.confirm")}
          </Button>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ explorer: the data table is the page */

function Explorer({ dataset }: { dataset: DatasetSummary }) {
  const { state, t, go, closeDataset, selectColumn, bridge } = useStudio();
  const lang = state.settings.language;
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<PreviewRows | null>(null);
  const [filter, setFilter] = useState("");
  const [jump, setJump] = useState("");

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
  const q = filter.trim().toLocaleLowerCase(lang === "tr" ? "tr" : "en");
  const visible = dataset.columns.map((c, index) => ({ c, index })).filter(({ c }) => !q || c.name.toLocaleLowerCase(lang === "tr" ? "tr" : "en").includes(q));
  const missing = dataset.columns.reduce((a, c) => a + c.n_missing, 0);
  const goto = () => {
    const n = Number(jump);
    if (Number.isInteger(n) && n >= 1 && n <= dataset.n_rows) setOffset(Math.floor((n - 1) / PAGE) * PAGE);
  };
  return (
    <div className="screen explorer">
      <div className="explorer-head">
        <div>
          <h1 className="selectable">{dataset.name}</h1>
          <div className="facts">
            <span className="num">{t("common.rows", { n: formatInteger(dataset.n_rows, lang) })}</span>
            <span className="dotsep num">{dataset.n_columns} {t("dataset.columns").toLowerCase()}</span>
            <span className="dotsep num">{formatBytes(dataset.n_bytes, lang)}</span>
            <span className="dotsep num">{formatInteger(missing, lang)} {t("dataset.missing").toLowerCase()}</span>
          </div>
          <div className="facts"><span className="faint small">{t("dataset.rawHash")}</span><Hash value={dataset.raw_sha256} label={t("dataset.rawHash")} /></div>
        </div>
        <div className="row-gap" style={{ flex: "none" }}>
          <Button variant="ghost" onClick={() => void closeDataset(dataset.dataset_id)}>{t("dataset.close")}</Button>
          <Button variant="primary" onClick={() => go("builder")}>{t("dataset.analyse")}</Button>
        </div>
      </div>

      {dataset.collisions.length > 0 && <p className="inline-alert" role="status"><TriangleAlert size={14} aria-hidden /> {t("dataset.collisions")}</p>}

      <div className="toolbar">
        <div className="search">
          <Search size={13} aria-hidden />
          <input className="input" value={filter} onChange={(e) => setFilter(e.target.value)} placeholder={t("dataset.filterColumns")} aria-label={t("dataset.filterColumns")} />
        </div>
        <input className="input num" style={{ width: 110 }} value={jump} inputMode="numeric" onChange={(e) => setJump(e.target.value)} onKeyDown={(e) => e.key === "Enter" && goto()} placeholder={t("dataset.goToRow")} aria-label={t("dataset.goToRow")} />
        <div className="pager">
          <span className="faint num">{page ? t("dataset.page", { from: formatInteger(from, lang), to: formatInteger(to, lang), total: formatInteger(dataset.n_rows, lang) }) : t("common.loading")}</span>
          <IconButton label={t("dataset.prev")} icon={<ChevronLeft size={15} aria-hidden />} disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))} />
          <IconButton label={t("dataset.next")} icon={<ChevronRight size={15} aria-hidden />} disabled={offset + PAGE >= dataset.n_rows} onClick={() => setOffset(offset + PAGE)} />
        </div>
      </div>

      <div className="table-wrap data-wrap" tabIndex={0} aria-label={t("dataset.preview")}>
        {visible.length === 0 ? (
          <p className="empty-line" style={{ padding: 16 }}>{t("dataset.noMatch")}</p>
        ) : (
          <table className="table table-compact data-table">
            <thead>
              <tr>
                <th className="r ord">#</th>
                {visible.map(({ c }) => (
                  <th key={c.id} className={`${c.kind === "numeric" ? "r" : ""} ${state.selectedColumn === c.name ? "sel" : ""}`}>
                    <button type="button" aria-pressed={state.selectedColumn === c.name} onClick={() => selectColumn(state.selectedColumn === c.name ? null : c.name)} title={`${c.display_name} · ${c.kind === "numeric" ? t("import.numeric") : t("import.text")}`}>
                      {c.kind === "numeric" ? <HashIcon size={12} className="type-ico numeric" aria-hidden /> : <TypeIcon size={12} className="type-ico" aria-hidden />}
                      <span>{c.display_name}</span>
                    </button>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {page?.rows.map((row, i) => (
                <tr key={page.first_ordinal + i}>
                  <td className="r ord faint num">{page.first_ordinal + i}</td>
                  {visible.map(({ c, index }) => {
                    const cell = row[index];
                    return (
                      <td key={c.id} className={`${c.kind === "numeric" ? "r num" : ""} ${state.selectedColumn === c.name ? "sel" : ""}`} title={typeof cell === "number" ? fullNumber(cell) : undefined}>
                        {cell === null || cell === undefined ? <span className="faint" aria-label={t("results.missing")}>·</span> : typeof cell === "number" ? formatCell(cell, c.name, lang) : cell}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      <p className="faint small pad-top">{t("dataset.valuesAsParsed")} <span className="mono">{shortHash(dataset.dataset_sha256)}</span></p>
    </div>
  );
}
