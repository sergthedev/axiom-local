import {
  ArrowRight,
  BarChart3,
  Command as CommandIcon,
  FileUp,
  FlaskConical,
  House,
  PanelLeft,
  PanelRight,
  Plus,
  Search,
  Settings as SettingsIcon,
  ShieldCheck,
  SlidersHorizontal,
  Table2,
  X,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent, type ReactNode } from "react";
import type { AnalysisPayload, Warning } from "../bridge/types";
import { Ax01Panel } from "../screens/Ax01";
import { Ax01StatusPill } from "./Ax01Status";
import { classifyWarning } from "../lib/warnings";
import { ColumnProfile } from "./ColumnProfile";
import { maybeTranslate } from "../i18n";
import { NARROW_INSPECTOR, NARROW_NAV } from "../lib/useWidth";
import { formatBytes, formatInteger, modKey } from "../lib/format";
import { useStudio, type Screen } from "../state/studio";
import { Mark } from "./Mark";
import { SubBrand } from "./SubBrand";
import { Badge, Button, Hash, IconButton, Kbd, KeyValue, Tooltip } from "./ui";

const NAV: { screen: Screen; icon: ReactNode; combo: string }[] = [
  { screen: "overview", icon: <House size={16} aria-hidden />, combo: "1" },
  { screen: "dataset", icon: <Table2 size={16} aria-hidden />, combo: "2" },
  { screen: "builder", icon: <SlidersHorizontal size={16} aria-hidden />, combo: "3" },
  { screen: "results", icon: <BarChart3 size={16} aria-hidden />, combo: "4" },
  { screen: "passports", icon: <ShieldCheck size={16} aria-hidden />, combo: "5" },
];
const NAV_LABEL: Record<Screen, "nav.overview" | "nav.dataset" | "nav.builder" | "nav.results" | "nav.passports" | "nav.settings"> = {
  overview: "nav.overview",
  dataset: "nav.dataset",
  builder: "nav.builder",
  results: "nav.results",
  passports: "nav.passports",
  settings: "nav.settings",
};

/* ---------------------------------------------------------------- title bar: breadcrumb, tabs, palette */

export function TitleBar({ onPalette, width, onDrawer }: { onPalette: () => void; width: number; onDrawer: () => void }) {
  const { state, t, go, activateDataset, closeDataset, setSettings, setCurrent, openCsv } = useStudio();
  const wide = width >= NARROW_INSPECTOR;
  return (
    <header className="titlebar" data-tauri-drag-region>
      <IconButton label={`${t("nav.toggleSidebar")} (${modKey}B)`} icon={<PanelLeft size={16} aria-hidden />} pressed={!state.settings.left_collapsed} onClick={() => void setSettings({ left_collapsed: !state.settings.left_collapsed })} />
      <nav className="crumb" aria-label="breadcrumb">
        <span>{t(NAV_LABEL[state.screen])}</span>
      </nav>
      <div className="tabs" role="tablist" aria-label={t("nav.workspace")}>
        {state.datasets.map((d) => (
          <div key={d.dataset_id} className="tab-wrap">
            <button type="button" role="tab" className="tab" aria-selected={state.screen === "dataset" && d.dataset_id === state.activeId} onClick={() => void activateDataset(d.dataset_id)}>
              <Table2 size={13} aria-hidden />
              <span className="label">{d.name}</span>
            </button>
            <button type="button" className="tab-x" aria-label={`${t("dataset.close")}: ${d.name}`} onClick={() => void closeDataset(d.dataset_id)}>
              <X size={12} aria-hidden />
            </button>
          </div>
        ))}
        {state.analyses.slice(0, 2).map((a) => (
          <button key={a.analysis_id} type="button" role="tab" className="tab" aria-selected={state.screen === "results" && a.analysis_id === state.currentId} onClick={() => { setCurrent(a.analysis_id); go("results"); }}>
            <BarChart3 size={13} aria-hidden />
            <span className="label">{t(`op.${a.operation}` as "op.inspect")}</span>
          </button>
        ))}
      </div>
      <IconButton label={t("welcome.open")} icon={<Plus size={16} aria-hidden />} onClick={() => void openCsv()} />
      <span className="drag" data-tauri-drag-region />
      <button type="button" className="palette-trigger" onClick={onPalette} aria-label={t("nav.palette")}>
        <Search size={13} aria-hidden />
        <span>{t("palette.placeholder").replace("…", "")}</span>
        <Kbd>{modKey}K</Kbd>
      </button>
      <IconButton label={`${t("nav.toggleInspector")} (${modKey}⌥B)`} icon={<PanelRight size={16} aria-hidden />} pressed={wide ? !state.settings.inspector_collapsed : undefined} onClick={() => (wide ? void setSettings({ inspector_collapsed: !state.settings.inspector_collapsed }) : onDrawer())} />
    </header>
  );
}

/* ---------------------------------------------------------------- navigation with a dataset and analysis tree */

export function NavPanel({ width }: { width: number }) {
  const { state, t, go, activateDataset, setCurrent, bridge } = useStudio();
  const collapsed = state.settings.left_collapsed || width < NARROW_NAV;
  const navWidth = collapsed ? 56 : state.settings.left_width;
  return (
    <nav className={`panel glass nav ${collapsed ? "collapsed" : ""}`} style={{ width: navWidth }} aria-label={t("nav.workspace")}>
      <div className="brand">
        <Mark size={24} title="AXIOM" />
        <span className="word">AXIOM</span>
      </div>
      <div className="nav-list">
        {NAV.map((item) => (
          <Tooltip key={item.screen} label={`${t(NAV_LABEL[item.screen])} (${modKey}${item.combo})`} side="right">
            <button type="button" className="nav-item" data-screen-target={item.screen} aria-current={state.screen === item.screen ? "page" : undefined} onClick={() => go(item.screen)}>
              {item.icon}
              <span>{t(NAV_LABEL[item.screen])}</span>
            </button>
          </Tooltip>
        ))}
      </div>
      {state.datasets.length > 0 && (
        <div className="nav-group nav-tree">
          <p className="eyebrow">{t("nav.datasets")}</p>
          {state.datasets.map((d) => (
            <button key={d.dataset_id} type="button" className="nav-item" aria-current={state.screen === "dataset" && d.dataset_id === state.activeId ? "page" : undefined} onClick={() => void activateDataset(d.dataset_id)}>
              <Table2 size={14} aria-hidden />
              <span>{d.name}</span>
            </button>
          ))}
        </div>
      )}
      {state.analyses.length > 0 && (
        <div className="nav-group nav-tree">
          <p className="eyebrow">{t("nav.analyses")}</p>
          {state.analyses.slice(0, 5).map((a) => (
            <button key={a.analysis_id} type="button" className="nav-item" aria-current={state.screen === "results" && a.analysis_id === state.currentId ? "page" : undefined} onClick={() => { setCurrent(a.analysis_id); go("results"); }}>
              <BarChart3 size={14} aria-hidden />
              <span>{t(`op.${a.operation}` as "op.inspect")}</span>
            </button>
          ))}
        </div>
      )}
      <div className="nav-spacer" />
      <Tooltip label={`${t("nav.settings")} (${modKey},)`} side="right">
        <button type="button" className="nav-item" data-screen-target="settings" aria-current={state.screen === "settings" ? "page" : undefined} onClick={() => go("settings")}>
          <SettingsIcon size={16} aria-hidden />
          <span>{t("nav.settings")}</span>
        </button>
      </Tooltip>
      {!collapsed && bridge.kind === "dev" && <p className="faint small" style={{ padding: "6px 12px 0" }}>{t("status.devBridge")}</p>}
      <ResizeHandle side="right" valueKey="left_width" min={200} max={300} current={state.settings.left_width} disabled={collapsed} />
    </nav>
  );
}

function ResizeHandle({ side, valueKey, min, max, current, disabled }: { side: "left" | "right"; valueKey: "left_width" | "inspector_width"; min: number; max: number; current: number; disabled?: boolean }) {
  const { setSettings, t } = useStudio();
  const [dragging, setDragging] = useState(false);
  const start = useRef({ x: 0, w: 0 });
  if (disabled) return null;
  const clamp = (v: number) => Math.round(Math.min(max, Math.max(min, v)));
  const onDown = (e: ReactPointerEvent<HTMLDivElement>) => {
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
    start.current = { x: e.clientX, w: current };
    setDragging(true);
  };
  const onMove = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (!dragging) return;
    const next = clamp(start.current.w + (e.clientX - start.current.x) * (side === "right" ? 1 : -1));
    (e.currentTarget.parentElement as HTMLElement).style.width = `${next}px`;
  };
  const onUp = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (!dragging) return;
    setDragging(false);
    void setSettings({ [valueKey]: clamp(start.current.w + (e.clientX - start.current.x) * (side === "right" ? 1 : -1)) });
  };
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    const dir = (e.key === "ArrowRight" ? 1 : -1) * (side === "right" ? 1 : -1);
    void setSettings({ [valueKey]: clamp(current + dir * (e.shiftKey ? 32 : 8)) });
  };
  return (
    <div className={`resizer ${side} ${dragging ? "dragging" : ""}`} role="separator" aria-orientation="vertical" aria-label={t("nav.toggleSidebar")} aria-valuenow={current} aria-valuemin={min} aria-valuemax={max} tabIndex={0} onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onKeyDown={onKey} />
  );
}

/* ---------------------------------------------------------------- contextual inspector and AX-01 panel */

export function InspectorPanel({ width, drawerOpen, onClose }: { width: number; drawerOpen: boolean; onClose: () => void }) {
  const { state, t } = useStudio();
  const [tab, setTab] = useState<"inspector" | "ax01">("inspector");
  const wide = width >= NARROW_INSPECTOR;
  if (wide ? state.settings.inspector_collapsed : !drawerOpen) return null;
  const w = Math.min(state.settings.inspector_width, 320);
  return (
    <aside className={`panel glass inspector ${wide ? "" : "drawer"}`} style={{ width: w }} aria-label={t("inspector.title")}>
      {wide && <ResizeHandle side="left" valueKey="inspector_width" min={280} max={360} current={state.settings.inspector_width} />}
      <div className="inspector-tabs">
        <div className="segmented" role="tablist" aria-label={t("inspector.title")}>
          <button type="button" role="tab" className="seg" aria-selected={tab === "inspector"} aria-checked={tab === "inspector"} onClick={() => setTab("inspector")}>{t("inspector.title")}</button>
          <button type="button" role="tab" className="seg" aria-selected={tab === "ax01"} aria-checked={tab === "ax01"} onClick={() => setTab("ax01")}>AX-01</button>
        </div>
        {!wide && <span className="grow" />}
        {!wide && <IconButton label={t("action.close")} icon={<X size={15} aria-hidden />} onClick={onClose} />}
      </div>
      <div className="inspector-body">{tab === "ax01" ? <Ax01Panel /> : <InspectorContent />}</div>
    </aside>
  );
}

function InspectorContent() {
  const { state, t, exportArtifact, createPassport, go, openRecent, openCsv } = useStudio();
  const lang = state.settings.language;
  const ds = state.datasets.find((d) => d.dataset_id === state.activeId);
  const analysis = state.analyses.find((a) => a.analysis_id === state.currentId) ?? state.analyses[0];
  const guard = state.running ? t("inspector.guardRunning") : state.review?.review.confirmation && !state.review.editing ? t("inspector.guardPending") : t("inspector.guardIdle");

  if (state.screen === "results" && analysis) return <ResultInspector analysis={analysis} onExport={() => void exportArtifact(analysis.analysis_id, "result")} onPassport={() => (analysis.passport ? go("passports") : void createPassport(analysis.analysis_id))} />;

  const draft = state.draft;
  if (draft && state.screen === "dataset") {
    // The schema review describes the file being reviewed, not the dataset that was open before it.
    const blocked = draft.probe.needs_choice.length > 0 || !!draft.probe.header_error || !draft.delimiter || !draft.decimal;
    return (
      <section className="insp-section">
        <h3>{t("inspector.reviewing")}</h3>
        <KeyValue rows={[
          [t("import.file"), <span key="n" className="selectable">{draft.probe.name}</span>],
          [t("dataset.size"), <span key="s" className="num">{formatBytes(draft.probe.file_size, lang)}</span>],
          [t("inspector.sampled"), <span key="r" className="num">{formatInteger(draft.probe.sample_records, lang)}</span>],
          [t("dataset.columns"), <span key="c" className="num">{draft.probe.columns.length}</span>],
          [t("inspector.readiness"), <Badge key="b" tone={blocked ? "warning" : "success"}>{blocked ? t("inspector.needsChoice") : t("inspector.readyToConfirm")}</Badge>],
        ]} />
        <p className="faint small pad-top">{t("inspector.reviewNote")}</p>
      </section>
    );
  }

  if (!ds && state.recent.length > 0) {
    // A returning person is not walked through "first steps": the latest result and the real next actions instead.
    const latest = state.recent[0]!;
    return (
      <section className="insp-section">
        <h3>{t("inspector.nextActions")}</h3>
        <ul className="next-actions">
          <li>
            <Button size="sm" icon={<ArrowRight size={14} aria-hidden />} onClick={() => void openRecent(latest)}>
              {t("welcome.continue")}: {t(`op.${latest.operation}` as "op.inspect")}
            </Button>
          </li>
          <li><Button size="sm" icon={<FileUp size={14} aria-hidden />} onClick={() => void openCsv()}>{t("welcome.dropTitle")}</Button></li>
          <li><Button size="sm" icon={<ShieldCheck size={14} aria-hidden />} onClick={() => go("passports")}>{t("nav.passports")}</Button></li>
        </ul>
        <p className="faint small pad-top">{t("inspector.nextActionsNote")}</p>
      </section>
    );
  }

  if (!ds) {
    return (
      <section className="insp-section">
        <h3>{t("inspector.firstSteps")}</h3>
        <ol className="steps">
          <li>{t("inspector.step1")}</li>
          <li>{t("inspector.step2")}</li>
          <li>{t("inspector.step3")}</li>
        </ol>
      </section>
    );
  }
  const col = ds.columns.find((c) => c.name === state.selectedColumn);
  return (
    <>
      <section className="insp-section">
        <h3><SubBrand name="guard" size={13} /></h3>
        <p className="muted">{guard}</p>
      </section>
      {col && state.screen === "dataset" && (
        <section className="insp-section">
          <h3>{t("inspector.column")}</h3>
          <p className="mono selectable" style={{ fontSize: 13, fontWeight: 500, marginBottom: 8 }}>{col.display_name}</p>
          <KeyValue rows={[
            [t("inspector.id"), <span key="i" className="mono">{col.id}</span>],
            [t("inspector.kind"), <Badge key="k" tone="neutral">{col.kind === "numeric" ? t("import.numeric") : t("import.text")}</Badge>],
            [t("inspector.missing"), <span key="m" className="num">{t("inspector.missingOf", { n: formatInteger(col.n_missing, lang), total: formatInteger(ds.n_rows, lang), pct: ds.n_rows ? ((col.n_missing / ds.n_rows) * 100).toFixed(1) : "0" })}</span>],
            ...(col.n_distinct != null ? ([[t("inspector.distinct"), <span key="d" className="num">{formatInteger(col.n_distinct, lang)}</span>]] as [ReactNode, ReactNode][]) : []),
          ]} />
          <ColumnProfile datasetId={ds.dataset_id} column={col} nRows={ds.n_rows} />
        </section>
      )}
      <section className="insp-section">
        <h3>{t("inspector.dataset")}</h3>
        <KeyValue rows={[
          [t("import.file"), <span key="n" className="selectable">{ds.name}</span>],
          [t("dataset.rows"), <span key="r" className="num">{formatInteger(ds.n_rows, lang)}</span>],
          [t("dataset.columns"), <span key="c" className="num">{ds.n_columns}</span>],
          [t("dataset.rawHash"), <Hash key="h" value={ds.raw_sha256} label={t("dataset.rawHash")} />],
          [t("dataset.logicalHash"), <Hash key="l" value={ds.dataset_sha256} label={t("dataset.logicalHash")} />],
        ]} />
      </section>
    </>
  );
}

function ResultInspector({ analysis, onExport, onPassport }: { analysis: AnalysisPayload; onExport: () => void; onPassport: () => void }) {
  const { t, state } = useStudio();
  const lang = state.settings.language;
  const plan = Object.entries(analysis.core.plan).filter(([k]) => k !== "schema_version" && k !== "operation");
  const res = analysis.core.result as Record<string, number>;
  const counts: [string, number][] = (
    analysis.operation === "relate" ? [["used", res.n_used], ["excluded", res.n_excluded], ["total", res.n_rows_total]]
    : analysis.operation === "cluster" ? [["eligible", res.n_eligible], ["excluded", res.n_excluded], ["total", res.n_rows_total]]
    : analysis.operation === "compare" ? [["total", res.n_rows_total], ["groups", res.n_groups]]
    : analysis.operation === "corr_matrix" ? [["total", res.n_rows_total], ["columns", (analysis.core.result as { columns?: unknown[] }).columns?.length ?? 0], ...((analysis.core.result as { listwise?: { n_used: number } | null }).listwise ? ([["used", (analysis.core.result as { listwise: { n_used: number } }).listwise.n_used]] as [string, number][]) : [])]
    : [["total", res.n_rows ?? 0]]
  ).filter((c): c is [string, number] => typeof c[1] === "number");
  return (
    <>
      <section className="insp-section">
        <h3>{t("results.method")}</h3>
        <p style={{ fontWeight: 600 }}>{t(`op.${analysis.operation}` as "op.inspect")}</p>
        <p className="muted small">{analysis.source === "rules" ? t("results.sourceRules") : t("results.sourceManual")}</p>
      </section>
      <section className="insp-section">
        <h3>{t("results.parameters")}</h3>
        <KeyValue rows={plan.map(([k, v]) => [<span key={k} className="faint">{k}</span>, <span key={`${k}v`} className="mono selectable" style={{ fontSize: 12 }}>{Array.isArray(v) ? v.join(", ") : String(v)}</span>])} />
      </section>
      <section className="insp-section">
        <h3>{t("results.observations")}</h3>
        <KeyValue rows={counts.map(([k, v]) => [<span key={k} className="faint">{maybeTranslate(lang, `inspector.count.${k}`) ?? k}</span>, <span key={`${k}v`} className="num">{formatInteger(v, lang)}</span>])} />
      </section>
      {analysis.core.warnings.length > 0 && (
        <section className="insp-section">
          <h3>{t("results.warnings")}</h3>
          <ul className="warnings">
            {analysis.core.warnings.map((w, i) => (<WarningItem key={`${w.code}-${i}`} warning={w} />))}
          </ul>
        </section>
      )}
      <section className="insp-section">
        <h3>{t("results.provenance")}</h3>
        <KeyValue rows={[
          [t("results.resultHash"), <Hash key="r" value={analysis.result_sha256} label={t("results.resultHash")} />],
          [t("preview.planDigest"), <Hash key="p" value={analysis.core.inputs.plan_sha256} label={t("preview.planDigest")} />],
          [t("dataset.rawHash"), <Hash key="d" value={analysis.core.inputs.raw_sha256} label={t("dataset.rawHash")} />],
        ]} />
        <p className="faint small pad-top">{analysis.provenance === "executed" ? t("results.computed") : t("results.saved")}</p>
        {!analysis.saved && analysis.provenance === "executed" && <p className="faint small">{analysis.save_error ? t("results.saveFailed", { code: analysis.save_error }) : t("results.notSaved")}</p>}
      </section>
      <section className="insp-section">
        <h3>{t("results.actions")}</h3>
        <div className="row-gap">
          <Button size="sm" onClick={onExport}>{t("results.export")}</Button>
          <Button size="sm" disabled={analysis.provenance !== "executed" && !analysis.passport} onClick={onPassport}>{analysis.passport ? t("results.viewPassport") : t("results.passport")}</Button>
        </div>
      </section>
    </>
  );
}

/* ---------------------------------------------------------------- status bar: real backend state only */

export function StatusBar() {
  const { state, t, bridge, restartEngine } = useStudio();
  const eng = state.engine;
  // The app's own version from the bundle's build record; the Core version stays one hover away.
  const [appVersion, setAppVersion] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    void bridge.buildInfo().then((b) => alive && b?.available && b.app_version && setAppVersion(b.app_version));
    return () => {
      alive = false;
    };
  }, [bridge]);
  const label = eng === "ready" ? t("status.ready") : eng === "starting" ? t("status.starting") : eng === "stopped" ? t("status.stopped") : t("status.failed");
  return (
    <footer className="statusbar">
      <span className="item" role="status">
        <span className={`dot ${eng === "ready" ? "ok" : eng === "starting" ? "busy" : "bad"}`} aria-hidden />
        {t("status.backend")}: {label}
        {(eng === "stopped" || eng === "failed") && <button type="button" className="link-btn" onClick={() => void restartEngine()}>{t("status.restart")}</button>}
      </span>
      {state.running && <span className="item"><span className="dot busy" aria-hidden /> {t("preview.running")}</span>}
      <span className="item"><SubBrand name="ax01" size={12} /> <Ax01StatusPill announce compact /></span>
      <span className="push item">{bridge.kind === "none" ? t("status.noBridge") : bridge.kind === "dev" ? t("status.devBridge") : t("status.local")}</span>
      {!state.persistent && <span className="item">{t("status.persistenceOff")}</span>}
      <span className="item mono" title={state.hello ? `Core axiom ${state.hello.axiom_version}` : undefined}>{appVersion ? `AXIOM Studio ${appVersion}` : state.hello ? `axiom ${state.hello.axiom_version}` : ""}</span>
    </footer>
  );
}

/* ---------------------------------------------------------------- command palette */

interface Command { id: string; label: string; icon: ReactNode; run: () => void; hint?: string }

export function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  return open ? <PaletteInner onClose={onClose} /> : null;
}

function PaletteInner({ onClose }: { onClose: () => void }) {
  const { t, go, openCsv, openSample, setSettings, state } = useStudio();
  const [query, setQuery] = useState("");
  const [index, setIndex] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => { input.current?.focus(); }, []);
  const commands = useMemo<Command[]>(() => {
    const goTo = (screen: Screen, icon: ReactNode, combo?: string): Command => ({ id: `go-${screen}`, label: `${t("palette.go")} ${t(NAV_LABEL[screen])}`, icon, run: () => go(screen), hint: combo });
    return [
      goTo("overview", <House size={15} aria-hidden />, `${modKey}1`),
      goTo("dataset", <Table2 size={15} aria-hidden />, `${modKey}2`),
      goTo("builder", <SlidersHorizontal size={15} aria-hidden />, `${modKey}3`),
      goTo("results", <BarChart3 size={15} aria-hidden />, `${modKey}4`),
      goTo("passports", <ShieldCheck size={15} aria-hidden />, `${modKey}5`),
      goTo("settings", <SettingsIcon size={15} aria-hidden />, `${modKey},`),
      { id: "open", label: t("palette.openCsv"), icon: <FileUp size={15} aria-hidden />, run: () => void openCsv(), hint: `${modKey}O` },
      { id: "sample", label: t("palette.sample"), icon: <FlaskConical size={15} aria-hidden />, run: () => void openSample() },
      { id: "new", label: t("palette.newAnalysis"), icon: <SlidersHorizontal size={15} aria-hidden />, run: () => go("builder") },
      { id: "theme", label: t("palette.theme"), icon: <CommandIcon size={15} aria-hidden />, run: () => void setSettings({ theme: state.settings.theme === "dark" ? "light" : "dark" }) },
      { id: "lang", label: t("palette.language"), icon: <CommandIcon size={15} aria-hidden />, run: () => void setSettings({ language: state.settings.language === "en" ? "tr" : "en" }) },
    ];
  }, [t, go, openCsv, openSample, setSettings, state.settings.theme, state.settings.language]);
  const loc = state.settings.language === "tr" ? "tr" : "en";
  const q = query.trim().toLocaleLowerCase(loc);
  const filtered = commands.filter((c) => !q || c.label.toLocaleLowerCase(loc).includes(q));
  const run = (c: Command | undefined) => { if (!c) return; onClose(); c.run(); };
  return (
    <div className="palette-backdrop" onMouseDown={onClose}>
      <div className="palette panel glass" role="dialog" aria-modal="true" aria-label={t("nav.palette")} onMouseDown={(e) => e.stopPropagation()}
        onKeyDown={(e) => {
          if (e.key === "Escape") onClose();
          if (e.key === "ArrowDown") { e.preventDefault(); setIndex((i) => Math.min(filtered.length - 1, i + 1)); }
          if (e.key === "ArrowUp") { e.preventDefault(); setIndex((i) => Math.max(0, i - 1)); }
          if (e.key === "Enter") { e.preventDefault(); run(filtered[index]); }
        }}>
        <div className="palette-input">
          <Search size={15} aria-hidden className="muted" />
          <input ref={input} value={query} onChange={(e) => { setQuery(e.target.value); setIndex(0); }} placeholder={t("palette.placeholder")} aria-label={t("palette.placeholder")} aria-controls="palette-list" role="combobox" aria-expanded aria-activedescendant={filtered[index] ? `cmd-${filtered[index]!.id}` : undefined} />
        </div>
        <ul id="palette-list" role="listbox" className="palette-list">
          {filtered.length === 0 && <li className="muted palette-empty">{t("palette.empty")}</li>}
          {filtered.map((c, i) => (
            <li key={c.id} id={`cmd-${c.id}`} role="option" aria-selected={i === index} className={i === index ? "active" : ""} onMouseEnter={() => setIndex(i)} onClick={() => run(c)}>
              {c.icon}
              <span>{c.label}</span>
              {c.hint && <Kbd>{c.hint}</Kbd>}
            </li>
          ))}
        </ul>
        <div className="palette-foot faint small">{t("palette.hint")}</div>
      </div>
    </div>
  );
}

/** One Core warning, translated when its code and text are known (the original stays one click away), otherwise verbatim. */
function WarningItem({ warning }: { warning: Warning }) {
  const { state, t } = useStudio();
  const lang = state.settings.language;
  const c = classifyWarning(warning);
  if (lang === "en" || c.kind === "verbatim") return <li><span>{warning.detail}</span></li>;
  const text =
    c.kind === "fixed" ? t(`warning.${c.code}` as "warning.not_causal")
    : c.kind === "small_sample" ? t("warning.small_sample", { n: c.n })
    : t("warning.small_group", { group: c.group, n: c.n });
  return (
    <li>
      <span>{text}</span>
      <details className="warning-original">
        <summary>{t("warning.original")}</summary>
        <span lang="en">{warning.detail}</span>
      </details>
    </li>
  );
}
