import { ArrowRight, Grid3x3, Group, Orbit, Pencil, Play, ScanSearch, Search, ShieldCheck, Spline, Square, TriangleAlert, Trash2 } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { ConfirmationView, DatasetSummary, OperationName, PlanInput, Review } from "../bridge/types";
import { Badge, Button, Card, EmptyState, Field, Hash, KeyValue, Kbd, Segmented, Tooltip } from "../components/ui";
import { SubBrand } from "../components/SubBrand";
import { formatInteger, modKey } from "../lib/format";
import { maybeTranslate } from "../i18n";
import { useStudio, type Mode } from "../state/studio";
import { Ax01Ask } from "./Ax01";
import { Ax01StatusPill, useAx01Activity } from "../components/Ax01Status";
import { EligibilityPreview } from "../components/EligibilityPreview";
import { ColumnChips, insertName } from "../components/ColumnChips";
import { preferAnalytic } from "../lib/display";

const OPS: OperationName[] = ["inspect", "relate", "compare", "cluster", "corr_matrix"];
const OP_ICON: Record<OperationName, ReactNode> = {
  inspect: <ScanSearch size={17} aria-hidden />,
  relate: <Spline size={17} aria-hidden />,
  compare: <Group size={17} aria-hidden />,
  cluster: <Orbit size={17} aria-hidden />,
  corr_matrix: <Grid3x3 size={17} aria-hidden />,
};
/** The Core's own column bounds for a correlation matrix (axiom.plan MIN/MAX_CORR_COLUMNS). */
const MATRIX_MIN = 2;
const MATRIX_MAX = 64;

interface FormState {
  op: OperationName;
  inspect: string[];
  x: string;
  y: string;
  method: "pearson" | "spearman";
  groupBy: string;
  measure: string;
  features: string[];
  k: string;
  seed: string;
  nInit: string;
  maxIter: string;
  tol: string;
  matrixColumns: string[];
  /** The method of a correlation matrix: null until the person chooses (no silent default). */
  matrixMethod: "pearson" | "spearman" | null;
  /** The missing-data policy of a correlation matrix: null until the person chooses (no silent default). */
  missing: "pairwise" | "listwise" | null;
}

function blankForm(ds: DatasetSummary): FormState {
  // Measures first: a year column is usually an index, so it is offered last (it can still be chosen).
  const numeric = preferAnalytic(ds.columns.filter((c) => c.kind === "numeric"));
  const text = ds.columns.filter((c) => c.kind === "text");
  // A sensible default grouping: the text column with the fewest distinct values (at least two).
  const grouping = [...text].filter((c) => (c.n_distinct ?? 0) >= 2).sort((a, b) => (a.n_distinct ?? 0) - (b.n_distinct ?? 0))[0] ?? text[0];
  return {
    op: "relate",
    inspect: ds.columns.slice(0, 3).map((c) => c.name),
    x: numeric[0]?.name ?? "",
    y: numeric[1]?.name ?? "",
    method: "pearson",
    groupBy: grouping?.name ?? "",
    measure: numeric[0]?.name ?? "",
    features: numeric.slice(0, 2).map((c) => c.name),
    k: "3",
    seed: "42",
    nInit: "10",
    maxIter: "300",
    tol: "0.0001",
    matrixColumns: numeric.slice(0, 6).map((c) => c.name),
    matrixMethod: null,
    missing: null,
  };
}

function formFromPlan(base: FormState, plan: Record<string, unknown>): FormState {
  const f = { ...base };
  const op = plan.operation as OperationName;
  f.op = op;
  if (op === "inspect") f.inspect = plan.columns as string[];
  if (op === "relate") {
    f.x = plan.x as string;
    f.y = plan.y as string;
    f.method = plan.method as "pearson" | "spearman";
  }
  if (op === "compare") {
    f.groupBy = plan.group_by as string;
    f.measure = plan.measure as string;
  }
  if (op === "cluster") {
    f.features = plan.features as string[];
    f.k = String(plan.k);
    if (plan.seed !== undefined) f.seed = String(plan.seed);
    if (plan.n_init !== undefined) f.nInit = String(plan.n_init);
    if (plan.max_iter !== undefined) f.maxIter = String(plan.max_iter);
    if (plan.tol !== undefined) f.tol = String(plan.tol);
  }
  if (op === "corr_matrix") {
    f.matrixColumns = plan.columns as string[];
    f.matrixMethod = plan.method as "pearson" | "spearman";
    f.missing = plan.missing as "pairwise" | "listwise";
  }
  return f;
}

export function BuilderScreen() {
  const { state, t } = useStudio();
  const dataset = state.datasets.find((d) => d.dataset_id === state.activeId);
  if (!dataset) {
    return (
      <div className="screen">
        <EmptyState icon={<Search size={22} />} title={t("builder.noDataset")} />
      </div>
    );
  }
  return <Builder key={dataset.dataset_id} dataset={dataset} />;
}

function Builder({ dataset }: { dataset: DatasetSummary }) {
  const { state, t, propose, proposeRules, proposeAx01, discardPlan, editPlan, runPlan, consumePrefill } = useStudio();
  const ax = useAx01Activity();
  const lang = state.settings.language;
  void lang;
  const [mode, setMode] = useState<Mode>(state.prefill ? "manual" : (state.review?.mode ?? "manual"));
  const [form, setForm] = useState<FormState>(() => (state.prefill ? formFromPlan(blankForm(dataset), state.prefill as unknown as Record<string, unknown>) : state.review?.mode === "manual" && state.review.review.confirmation ? formFromPlan(blankForm(dataset), state.review.review.confirmation.plan) : blankForm(dataset)));
  // A follow-up suggested in Insights only fills this form (above); it is consumed once and never runs by itself.
  useEffect(() => {
    if (state.prefill) consumePrefill();
  }, [state.prefill, consumePrefill]);
  const [request, setRequest] = useState("");
  const review = state.review;
  // An example built from this dataset's own columns, never from names it does not have.
  const examplePair = preferAnalytic(dataset.columns.filter((c) => c.kind === "numeric"));
  const placeholder = examplePair.length >= 2 ? t("rules.placeholderData", { a: examplePair[0]!.name, b: examplePair[1]!.name }) : t("rules.placeholder");
  const chips = <ColumnChips columns={dataset.columns} disabled={state.reviewing} onInsert={(name) => setRequest((r) => insertName(r, name))} />;
  const showPreview = !!review && !review.editing && review.review.status === "awaiting_confirmation";
  const numeric = dataset.columns.filter((c) => c.kind === "numeric");
  const text = dataset.columns.filter((c) => c.kind === "text");

  const groupCol = text.find((c) => c.name === form.groupBy);
  const groupHint = form.op === "compare" && groupCol?.n_distinct != null && groupCol.n_distinct > dataset.n_rows * 0.5 ? t("builder.manyGroups", { n: groupCol.n_distinct }) : null;

  const sideRef = useRef<HTMLDivElement>(null);
  const token = review?.review.confirmation?.token;
  useEffect(() => {
    // In a single-column layout the review sits below the form: bring it into view when it appears.
    if (token && !review?.editing) sideRef.current?.scrollIntoView?.({ block: "nearest", behavior: "smooth" });
  }, [token, review?.editing]);

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => setForm((f) => ({ ...f, [key]: value }));

  const { plan, problem } = useMemo(() => buildPlan(form, dataset, (k) => t(k), state.hello?.limits.max_k ?? 64), [form, dataset, t, state.hello]);

  // Keyboard: Mod+Enter reviews the plan, or runs a reviewed one. Only real key presses count.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.metaKey || e.ctrlKey) || e.key !== "Enter" || !e.isTrusted) return;
      e.preventDefault();
      if (showPreview) void runPlan({ isTrusted: e.isTrusted });
      else if (mode === "manual" && plan && !state.reviewing) void propose(plan);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [showPreview, mode, plan, state.reviewing, propose, runPlan]);

  const editFromReview = () => {
    const confirmation = review?.review.confirmation;
    if (confirmation) setForm((f) => formFromPlan(f, confirmation.plan));
    setMode("manual");
    editPlan();
  };

  return (
    <div className="screen builder">
      <div className="screen-head">
        <div>
          <p className="eyebrow">{dataset.name}</p>
          <h1>{t("builder.title")}</h1>
        </div>
        <div className="row-gap">
          <Ax01StatusPill prefix={t("mode.ax01")} />
        <Segmented
          label={t("builder.mode")}
          value={mode}
          onChange={setMode}
          options={[
            { value: "manual", label: t("mode.manual") },
            { value: "rules", label: t("mode.rules") },
            { value: "ax01", label: t("mode.ax01"), hint: ax.state === "ready" || ax.working ? t("mode.ax01.descReady") : t("mode.ax01.desc") },
          ]}
        />
        </div>
      </div>

      <div className="builder-grid">
        <div className="builder-form">
          {mode === "manual" && (
            <div className="methods" role="radiogroup" aria-label={t("builder.operation")}>
              <p className="step-title">{t("builder.stepMethod")}</p>
              {OPS.map((op) => (
                <button key={op} type="button" role="radio" aria-checked={form.op === op} className="method" onClick={() => set("op", op)}>
                  <span className="method-ico">{OP_ICON[op]}</span>
                  <span>
                    <span className="method-name">{t(`op.${op}` as "op.inspect")}</span>
                    <br />
                    <span className="method-desc">{t(`op.${op}.desc` as "op.inspect.desc")}</span>
                  </span>
                </button>
              ))}
            </div>
          )}

          {mode === "manual" && (
            <Card title={t("builder.stepInputs")}>
              {form.op === "inspect" && (
                <ColumnChecklist
                  columns={dataset.columns}
                  selected={form.inspect}
                  onChange={(v) => set("inspect", v)}
                  allLabel={t("builder.selectAll")}
                  clearLabel={t("builder.clear")}
                />
              )}
              {form.op === "relate" && (
                <div className="form-grid">
                  <Field label={t("builder.x")}>
                    <ColumnSelect columns={numeric} value={form.x} onChange={(v) => set("x", v)} placeholder={t("builder.choose")} />
                  </Field>
                  <Field label={t("builder.y")}>
                    <ColumnSelect columns={numeric} value={form.y} onChange={(v) => set("y", v)} placeholder={t("builder.choose")} />
                  </Field>
                  <Field label={t("builder.method")}>
                    <div>
                      <Segmented label={t("builder.method")} value={form.method} onChange={(v) => set("method", v)} options={[{ value: "pearson", label: t("builder.pearson") }, { value: "spearman", label: t("builder.spearman") }]} />
                    </div>
                  </Field>
                </div>
              )}
              {form.op === "compare" && (
                <div className="form-grid">
                  <Field label={t("builder.groupBy")} hint={groupHint ?? undefined}>
                    <ColumnSelect columns={text} value={form.groupBy} onChange={(v) => set("groupBy", v)} placeholder={t("builder.choose")} suffix={(c) => (c.n_distinct != null ? ` · ${t("builder.distinct", { n: c.n_distinct })}` : "")} />
                  </Field>
                  <Field label={t("builder.measure")}>
                    <ColumnSelect columns={numeric} value={form.measure} onChange={(v) => set("measure", v)} placeholder={t("builder.choose")} />
                  </Field>
                </div>
              )}
              {form.op === "cluster" && (
                <>
                  <p className="field-label">{t("builder.features")}</p>
                  <ColumnChecklist columns={numeric} selected={form.features} onChange={(v) => set("features", v)} allLabel={t("builder.selectAll")} clearLabel={t("builder.clear")} />
                  <div className="form-grid pad-top">
                    <Field label={t("builder.k")}>
                      <input className="input num" inputMode="numeric" value={form.k} onChange={(e) => set("k", e.target.value)} />
                    </Field>
                  </div>
                  <details className="advanced">
                    <summary>{t("builder.advanced")}</summary>
                    <div className="form-grid pad-top">
                      <Field label={t("builder.seed")}><input className="input num" inputMode="numeric" value={form.seed} onChange={(e) => set("seed", e.target.value)} /></Field>
                      <Field label={t("builder.nInit")}><input className="input num" inputMode="numeric" value={form.nInit} onChange={(e) => set("nInit", e.target.value)} /></Field>
                      <Field label={t("builder.maxIter")}><input className="input num" inputMode="numeric" value={form.maxIter} onChange={(e) => set("maxIter", e.target.value)} /></Field>
                      <Field label={t("builder.tol")}><input className="input num" inputMode="decimal" value={form.tol} onChange={(e) => set("tol", e.target.value)} /></Field>
                    </div>
                  </details>
                </>
              )}
              {form.op === "corr_matrix" && (
                <>
                  <p className="field-label">{t("builder.matrixColumns", { min: MATRIX_MIN, max: MATRIX_MAX })}</p>
                  <ColumnChecklist columns={numeric} selected={form.matrixColumns} onChange={(v) => set("matrixColumns", v)} allLabel={t("builder.selectAll")} clearLabel={t("builder.clear")} />
                  <div className="form-grid pad-top">
                    <Field label={t("builder.method")} hint={t("builder.methodHint")}>
                      <div>
                        <Segmented label={t("builder.method")} value={form.matrixMethod} onChange={(v) => set("matrixMethod", v)} options={[{ value: "pearson", label: t("builder.pearson") }, { value: "spearman", label: t("builder.spearman") }]} />
                      </div>
                    </Field>
                    <Field label={t("builder.missing")} hint={t("builder.missingHint")}>
                      <div>
                        <Segmented label={t("builder.missing")} value={form.missing} onChange={(v) => set("missing", v)} options={[{ value: "pairwise", label: t("builder.missing.pairwise"), hint: t("builder.missing.pairwiseHint") }, { value: "listwise", label: t("builder.missing.listwise"), hint: t("builder.missing.listwiseHint") }]} />
                      </div>
                    </Field>
                  </div>
                </>
              )}
              <div className="action-row">
                {problem && <span className="muted">{problem}</span>}
                <span className="grow" />
                <Button variant="primary" icon={<ArrowRight size={15} aria-hidden />} busy={state.reviewing} disabled={!plan || state.running} onClick={() => plan && void propose(plan)}>
                  {state.reviewing ? t("builder.reviewing") : t("builder.review")}
                </Button>
                <span className="faint small"><Kbd>{modKey}</Kbd> <Kbd>↵</Kbd></span>
              </div>
            </Card>
          )}

          {mode === "rules" && (
            <Card title={t("rules.title")}>
              <p className="muted pad-bottom">{t("rules.lede")}</p>
              <Field label={t("ax01.input")}>
                <textarea className="input textarea" rows={3} value={request} maxLength={2000} placeholder={placeholder} onChange={(e) => setRequest(e.target.value)} />
              </Field>
              {chips}
              <div className="action-row">
                <span className="grow" />
                <Button variant="primary" busy={state.reviewing} disabled={!request.trim() || state.running} onClick={() => void proposeRules(request)}>
                  {t("rules.submit")}
                </Button>
              </div>
              {review?.mode === "rules" && review.review.router_input && (
                <details className="advanced pad-top">
                  <summary>{t("rules.saw")}</summary>
                  <pre className="mono-block selectable">{JSON.stringify(review.review.router_input, null, 2)}</pre>
                  {review.review.candidate_text && (
                    <>
                      <p className="field-label pad-top">{t("rules.candidate")}</p>
                      <pre className="mono-block selectable">{review.review.candidate_text}</pre>
                    </>
                  )}
                </details>
              )}
            </Card>
          )}

          {mode === "ax01" && (
            <Card title={t("ax01.title")}>
              <Ax01Ask request={request} onRequest={setRequest} onAsk={() => void proposeAx01(request)} placeholder={placeholder} chips={chips} />
              {review?.mode === "ax01" && review.review.router_input && (
                <details className="advanced pad-top">
                  <summary>{t("ax01.saw")}</summary>
                  <pre className="mono-block selectable">{JSON.stringify(review.review.router_input, null, 2)}</pre>
                  {review.review.candidate_text !== undefined && (
                    <>
                      <p className="field-label pad-top">{t("ax01.candidate")}</p>
                      <pre className="mono-block selectable">{review.review.candidate_text}</pre>
                    </>
                  )}
                </details>
              )}
            </Card>
          )}
        </div>

        <div className="builder-side" ref={sideRef}>
          {state.reviewing && !review && <Card><p className="muted">{t("builder.reviewing")}</p></Card>}
          {review && review.review.status !== "awaiting_confirmation" && <ReviewIssue review={review.review} />}
          {showPreview && review.review.confirmation && (
            <PlanPreview
              view={review.review.confirmation}
              dataset={dataset}
              running={state.running}
              onRun={(e) => void runPlan({ isTrusted: e.nativeEvent.isTrusted })}
              onEdit={editFromReview}
              onDiscard={() => void discardPlan()}
            />
          )}
          {!review && !state.reviewing && (
            <div className="placeholder">
              <ShieldCheck size={18} aria-hidden />
              <h2>{t("preview.title")}</h2>
              <p>{t("preview.lede")}</p>
            </div>
          )}
          {review?.editing && <div className="placeholder"><p>{t("preview.stale")}</p></div>}
        </div>
      </div>
    </div>
  );
}

function buildPlan(form: FormState, ds: DatasetSummary, t: (k: Parameters<ReturnType<typeof useStudio>["t"]>[0], v?: Record<string, string | number>) => string, maxK: number): { plan: PlanInput | null; problem: string | null } {
  const numeric = ds.columns.filter((c) => c.kind === "numeric");
  const text = ds.columns.filter((c) => c.kind === "text");
  switch (form.op) {
    case "inspect":
      return form.inspect.length ? { plan: { operation: "inspect", columns: form.inspect }, problem: null } : { plan: null, problem: t("builder.needsSelection") };
    case "relate":
      if (!numeric.length) return { plan: null, problem: t("builder.needNumeric") };
      if (!form.x || !form.y) return { plan: null, problem: t("builder.needsSelection") };
      if (form.x === form.y) return { plan: null, problem: t("builder.sameColumn") };
      return { plan: { operation: "relate", x: form.x, y: form.y, method: form.method }, problem: null };
    case "compare":
      if (!text.length) return { plan: null, problem: t("builder.needText") };
      if (!numeric.length) return { plan: null, problem: t("builder.needNumeric") };
      if (!form.groupBy || !form.measure) return { plan: null, problem: t("builder.needsSelection") };
      return { plan: { operation: "compare", group_by: form.groupBy, measure: form.measure }, problem: null };
    case "cluster": {
      if (form.features.length < 2) return { plan: null, problem: t("builder.tooFewFeatures") };
      const k = Number(form.k);
      if (!Number.isInteger(k) || k < 2 || k > maxK) return { plan: null, problem: t("builder.badK", { max: maxK }) };
      const seed = Number(form.seed), nInit = Number(form.nInit), maxIter = Number(form.maxIter), tol = Number(form.tol);
      if (![seed, nInit, maxIter].every(Number.isInteger) || !Number.isFinite(tol)) return { plan: null, problem: t("builder.needsSelection") };
      return { plan: { operation: "cluster", features: form.features, k, seed, n_init: nInit, max_iter: maxIter, tol }, problem: null };
    }
    case "corr_matrix": {
      const chosen = form.matrixColumns.filter((c) => numeric.some((n) => n.name === c));
      if (chosen.length < MATRIX_MIN || chosen.length > MATRIX_MAX) return { plan: null, problem: t("builder.matrixCount", { min: MATRIX_MIN, max: MATRIX_MAX }) };
      if (form.matrixMethod === null && form.missing === null) return { plan: null, problem: t("builder.needsBoth") };
      if (form.matrixMethod === null) return { plan: null, problem: t("builder.needsMethod") };
      if (form.missing === null) return { plan: null, problem: t("builder.needsMissing") };
      return { plan: { operation: "corr_matrix", columns: chosen, method: form.matrixMethod, missing: form.missing }, problem: null };
    }
  }
}

function ColumnSelect({ columns, value, onChange, placeholder, suffix }: { columns: { name: string; display_name: string; n_distinct?: number | null }[]; value: string; onChange: (v: string) => void; placeholder: string; suffix?: (c: { n_distinct?: number | null }) => string }) {
  return (
    <select className="input select" value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="" disabled>{placeholder}</option>
      {columns.map((c) => (
        <option key={c.name} value={c.name}>{c.display_name}{suffix ? suffix(c) : ""}</option>
      ))}
    </select>
  );
}

function ColumnChecklist({ columns, selected, onChange, allLabel, clearLabel }: { columns: { name: string; display_name: string; kind: string }[]; selected: string[]; onChange: (v: string[]) => void; allLabel: string; clearLabel: string }) {
  const { t } = useStudio();
  const toggle = (name: string) => onChange(selected.includes(name) ? selected.filter((n) => n !== name) : columns.map((c) => c.name).filter((n) => n === name || selected.includes(n)));
  return (
    <div>
      <div className="check-tools">
        <button type="button" className="link-btn" onClick={() => onChange(columns.map((c) => c.name))}>{allLabel}</button>
        <button type="button" className="link-btn" onClick={() => onChange([])}>{clearLabel}</button>
      </div>
      <div className="check-grid">
        {columns.map((c) => (
          <label key={c.name} className={`check ${selected.includes(c.name) ? "on" : ""}`}>
            <input type="checkbox" checked={selected.includes(c.name)} onChange={() => toggle(c.name)} />
            <span className="mono">{c.display_name}</span>
            <span className="faint small">{c.kind === "numeric" ? t("import.numeric") : t("import.text")}</span>
          </label>
        ))}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ exact Guard preview */

/** Operations whose Core run checks for cancellation between units of work (today the correlation matrix). */
const CANCELLABLE: OperationName[] = ["corr_matrix"];

function PlanPreview({ view, dataset, running, onRun, onEdit, onDiscard }: { view: ConfirmationView; dataset: DatasetSummary; running: boolean; onRun: (e: React.MouseEvent) => void; onEdit: () => void; onDiscard: () => void }) {
  const { t, state, cancelRun } = useStudio();
  const lang = state.settings.language;
  const params = Object.entries(view.parameters);
  const cancellable = CANCELLABLE.includes(view.operation);
  // A stop is a request: it takes effect at the run's next checkpoint, or the run finishes anyway.
  // Keyed by the one-shot preview token, so it can never carry over to another run.
  const [stopFor, setStopFor] = useState<string | null>(null);
  const stopRequested = running && stopFor === view.token;
  return (
    <section className="review-panel" aria-label={t("preview.title")}>
      <h2>{t("preview.title")}</h2>
      <div className="guard-line"><SubBrand name="guard" size={13} /><Badge tone="info" icon={<ShieldCheck size={12} aria-hidden />}>{t("inspector.guardPending")}</Badge></div>
      <p className="muted">{t("preview.lede")}</p>
      {view.source === "model" && <p className="inline-alert" role="note"><TriangleAlert size={14} aria-hidden /> <span>{t("ax01.reviewNotice")}</span></p>}
      <div className="action-row action-row-top">
        <Button size="sm" variant="ghost" icon={<Trash2 size={14} aria-hidden />} onClick={onDiscard} disabled={running}>{t("preview.cancel")}</Button>
        <Button size="sm" icon={<Pencil size={14} aria-hidden />} onClick={onEdit} disabled={running}>{t("preview.edit")}</Button>
        <span className="grow" />
        {cancellable && running && (
          <Button
            size="sm"
            icon={<Square size={14} aria-hidden />}
            disabled={stopRequested}
            onClick={() => {
              setStopFor(view.token);
              void cancelRun();
            }}
          >
            {stopRequested ? t("preview.stopRequested") : t("preview.stop")}
          </Button>
        )}
        <Tooltip label={cancellable ? t("preview.canCancelRunning") : t("preview.noCancelRunning")}>
          <Button size="sm" variant="primary" icon={<Play size={14} aria-hidden />} busy={running} onClick={onRun}>
            {running ? t("preview.running") : t("preview.run")}
          </Button>
        </Tooltip>
      </div>
      {running && <p className="faint small pad-bottom" role="status">{cancellable ? (stopRequested ? t("preview.stopRequestedNote") : t("preview.canCancelRunning")) : t("preview.noCancelRunning")}</p>}
      <KeyValue
        rows={[
          [t("preview.source"), <Badge key="s" tone="info" icon={<ShieldCheck size={12} aria-hidden />}>{maybeTranslate(lang, `preview.source.${view.source}`) ?? view.source}</Badge>],
          [t("preview.operation"), <strong key="o">{t(`op.${view.operation}` as "op.inspect")}</strong>],
          [
            t("preview.columns"),
            <ul key="c" className="plan-cols">
              {view.columns.map((c, i) => (
                <li key={i}>
                  <span className="role">{maybeTranslate(lang, `preview.role.${c.role}`) ?? c.role}</span>
                  <span className="mono selectable">{c.name}</span>
                  <span className="faint small">{c.id} · {c.kind === "numeric" ? t("import.numeric") : t("import.text")}</span>
                </li>
              ))}
            </ul>,
          ],
          ...(params.length
            ? ([[t("preview.parameters"), <ul key="p" className="plan-params">{params.map(([k, v]) => <li key={k}><span className="faint">{k}</span> <span className="mono">{String(v)}</span></li>)}</ul>]] as [React.ReactNode, React.ReactNode][])
            : []),
          [t("preview.missing"), <div key="m"><span>{view.missing_values}</span><EligibilityPreview view={view} datasetId={dataset.dataset_id} /></div>],
          [t("preview.dataset"), <span key="d" className="selectable">{dataset.name} · {t("preview.dataset.rows", { n: formatInteger(dataset.n_rows, lang) })} · <Hash value={view.dataset_raw_sha256} label={t("dataset.rawHash")} /></span>],
          [t("preview.planDigest"), <Hash key="h" value={view.plan_sha256} label={t("preview.planDigest")} />],
          [t("preview.policy"), <span key="pol" className="mono faint small">{view.policy_version} · {view.guard_policy_version}</span>],
        ]}
      />
      <p className="faint small pad-top">{t("preview.expires", { minutes: Math.round(view.ttl_seconds / 60) })}</p>
    </section>
  );
}

function ReviewIssue({ review }: { review: Review }) {
  const { t, state } = useStudio();
  const lang = state.settings.language;
  const key = review.code ? maybeTranslate(lang, `err.${review.code}`) : null;
  // CLARIFY and REJECT carry a reason from a fixed vocabulary (axiom_router.contract): say it in plain words.
  const reasonText = review.reason ? maybeTranslate(lang, `reason.${review.reason}`) : null;
  const model = state.review?.mode === "ax01";
  const title = model
    ? review.status === "clarify"
      ? t("ax01.clarify")
      : review.status === "reject"
        ? t("ax01.reject")
        : (maybeTranslate(lang, `ax01.review.${review.status}`) ?? t("preview.refused"))
    : review.status === "clarify"
      ? t("rules.clarify")
      : review.status === "reject"
        ? t("rules.reject")
        : t("preview.refused");
  return (
    <Card title={title} className="issue-card">
      <p className="inline-alert" role="alert"><TriangleAlert size={14} aria-hidden /> <span>{reasonText ?? key ?? review.diagnostic?.message[lang] ?? review.reason ?? review.code ?? review.status}</span></p>
      <KeyValue
        rows={[
          [t("review.status"), <span key="s" className="mono">{review.status}</span>],
          ...(review.code ? ([[t("review.code"), <span key="c" className="mono">{review.code}</span>]] as [React.ReactNode, React.ReactNode][]) : []),
          ...(review.reason ? ([[t("review.reasonCode"), <span key="r" className="mono">{review.reason}</span>]] as [React.ReactNode, React.ReactNode][]) : []),
          ...(review.diagnostic?.route ? ([[t("review.route"), <span key="rt" className="mono">{review.diagnostic.route}{review.diagnostic.pack ? ` · ${review.diagnostic.pack.pack_id} ${review.diagnostic.pack.pack_version}` : ""}</span>]] as [React.ReactNode, React.ReactNode][]) : []),
          ...(review.diagnostic ? ([[t("review.diagnostic"), <span key="dg" className="mono selectable">{review.diagnostic.id}</span>]] as [React.ReactNode, React.ReactNode][]) : []),
        ]}
      />
      <p className="faint small pad-top">{model ? t("ax01.review.nothingRun") : t("preview.discarded")}</p>
      {model && state.review?.review.metrics && <p className="faint small mono">{state.review.review.metrics.elapsed_ms != null ? `${Math.round(state.review.review.metrics.elapsed_ms)} ms` : ""}</p>}
    </Card>
  );
}
