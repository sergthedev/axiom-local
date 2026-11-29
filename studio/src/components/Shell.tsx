import {
  BarChart3,
  Command as CommandIcon,
  Cpu,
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
import { Ax01Panel } from "../screens/BuilderScreen";
import { formatInteger, modKey } from "../lib/format";
import { useStudio, type Screen } from "../state/studio";
import { Mark } from "./Mark";
import { Badge, Hash, IconButton, Kbd, KeyValue, Tooltip } from "./ui";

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

/* ---------------------------------------------------------------- title bar with dataset and analysis tabs */

export function TitleBar({ onPalette }: { onPalette: () => void }) {
  const { state, t, go, activateDataset, closeDataset, setSettings, setCurrent, openCsv } = useStudio();
  const collapsedLeft = state.settings.left_collapsed;
  const collapsedRight = state.settings.inspector_collapsed;
  return (
    <header className="titlebar" data-tauri-drag-region>
      <IconButton label={`${t("nav.toggleSidebar")} (${modKey}B)`} icon={<PanelLeft size={16} aria-hidden />} pressed={!collapsedLeft} onClick={() => void setSettings({ left_collapsed: !collapsedLeft })} />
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
        {state.analyses.slice(0, 3).map((a) => (
          <button key={a.analysis_id} type="button" role="tab" className="tab" aria-selected={state.screen === "results" && a.analysis_id === state.currentId} onClick={() => { setCurrent(a.analysis_id); go("results"); }}>
            <BarChart3 size={13} aria-hidden />
            <span className="label">{t(`op.${a.operation}` as "op.inspect")} · {a.dataset_name}</span>
          </button>
        ))}
      </div>
      <IconButton label={t("welcome.open")} icon={<Plus size={16} aria-hidden />} onClick={() => void openCsv()} />
      <span className="drag" data-tauri-drag-region />
      <button type="button" className="palette-trigger" onClick={onPalette} aria-label={t("nav.palette")}>
        <Search size={13} aria-hidden />
        <span>{t("palette.placeholder").replace("…", "")}</span>
        <Kbd>{modKey}</Kbd>
        <Kbd>K</Kbd>
      </button>
      <IconButton label={`${t("nav.toggleInspector")} (${modKey}⌥B)`} icon={<PanelRight size={16} aria-hidden />} pressed={!collapsedRight} onClick={() => void setSettings({ inspector_collapsed: !collapsedRight })} />
    </header>
  );
}

/* ---------------------------------------------------------------- navigation */

export function NavPanel() {
  const { state, t, go, bridge } = useStudio();
  const collapsed = state.settings.left_collapsed;
  const width = collapsed ? 64 : state.settings.left_width;
  return (
    <nav className={`panel glass nav ${collapsed ? "collapsed" : ""}`} style={{ width }} aria-label={t("nav.workspace")}>
      <div className="brand">
        <Mark size={30} brushed />
        <div className="text">
          <div className="word">AXIOM</div>
          <div className="sub">Studio</div>
        </div>
      </div>
      <div className="nav-section">
        <p className="eyebrow">{t("nav.workspace")}</p>
        {NAV.map((item) => (
          <Tooltip key={item.screen} label={t(NAV_LABEL[item.screen])} side="right">
            <button type="button" className="nav-item" aria-current={state.screen === item.screen ? "page" : undefined} onClick={() => go(item.screen)}>
              {item.icon}
              <span>{t(NAV_LABEL[item.screen])}</span>
              <span className="kbd"><Kbd>{modKey}{item.combo}</Kbd></span>
            </button>
          </Tooltip>
        ))}
      </div>
      <div className="nav-spacer" />
      <Tooltip label={t("nav.settings")} side="right">
        <button type="button" className="nav-item" aria-current={state.screen === "settings" ? "page" : undefined} onClick={() => go("settings")}>
          <SettingsIcon size={16} aria-hidden />
          <span>{t("nav.settings")}</span>
          <span className="kbd"><Kbd>{modKey},</Kbd></span>
        </button>
      </Tooltip>
      {!collapsed && bridge.kind === "dev" && <p className="faint small dev-note">{t("status.devBridge")}</p>}
      <ResizeHandle side="right" valueKey="left_width" min={200} max={420} current={state.settings.left_width} disabled={collapsed} />
    </nav>
  );
}

function ResizeHandle({ side, valueKey, min, max, current, disabled }: { side: "left" | "right"; valueKey: "left_width" | "inspector_width"; min: number; max: number; current: number; disabled?: boolean }) {
  const { setSettings, t } = useStudio();
  const [dragging, setDragging] = useState(false);
  const start = useRef({ x: 0, w: 0 });
  if (disabled) return null;
  const onDown = (e: ReactPointerEvent<HTMLDivElement>) => {
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
    start.current = { x: e.clientX, w: current };
    setDragging(true);
  };
  const onMove = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (!dragging) return;
    const delta = e.clientX - start.current.x;
    const next = Math.round(Math.min(max, Math.max(min, start.current.w + (side === "right" ? delta : -delta))));
    document.documentElement.style.setProperty(`--live-${valueKey}`, `${next}px`);
    (e.currentTarget.parentElement as HTMLElement).style.width = `${next}px`;
  };
  const onUp = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (!dragging) return;
    setDragging(false);
    const delta = e.clientX - start.current.x;
    const next = Math.round(Math.min(max, Math.max(min, start.current.w + (side === "right" ? delta : -delta))));
    void setSettings({ [valueKey]: next });
  };
  const onKey = (e: React.KeyboardEvent) => {
    const step = e.shiftKey ? 32 : 8;
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      e.preventDefault();
      const dir = (e.key === "ArrowRight" ? 1 : -1) * (side === "right" ? 1 : -1);
      void setSettings({ [valueKey]: Math.min(max, Math.max(min, current + dir * step)) });
    }
  };
  return (
    <div
      className={`resizer ${side} ${dragging ? "dragging" : ""}`}
      role="separator"
      aria-orientation="vertical"
      aria-label={t("nav.toggleSidebar")}
      aria-valuenow={current}
      aria-valuemin={min}
      aria-valuemax={max}
      tabIndex={0}
      onPointerDown={onDown}
      onPointerMove={onMove}
      onPointerUp={onUp}
      onKeyDown={onKey}
    />
  );
}

/* ---------------------------------------------------------------- inspector and AX-01 panel */

export function InspectorPanel() {
  const { state, t } = useStudio();
  const [tab, setTab] = useState<"inspector" | "ax01">("inspector");
  if (state.settings.inspector_collapsed) return null;
  const lang = state.settings.language;
  const ds = state.datasets.find((d) => d.dataset_id === state.activeId);
  const col = ds?.columns.find((c) => c.name === state.selectedColumn);
  const guard = state.running ? t("inspector.guardRunning") : state.review?.review.confirmation && !state.review.editing ? t("inspector.guardPending") : t("inspector.guardIdle");
  return (
    <aside className="panel glass inspector" style={{ width: state.settings.inspector_width }} aria-label={t("inspector.title")}>
      <ResizeHandle side="left" valueKey="inspector_width" min={280} max={560} current={state.settings.inspector_width} />
      <div className="inspector-tabs" role="tablist">
        <button type="button" role="tab" className="tab" aria-selected={tab === "inspector"} onClick={() => setTab("inspector")}>
          <SlidersHorizontal size={13} aria-hidden /> <span className="label">{t("inspector.title")}</span>
        </button>
        <button type="button" role="tab" className="tab" aria-selected={tab === "ax01"} onClick={() => setTab("ax01")}>
          <Cpu size={13} aria-hidden /> <span className="label">{t("ax01.title")}</span>
        </button>
      </div>
      <div className="inspector-body">
        {tab === "ax01" ? (
          <Ax01Panel />
        ) : (
          <>
            <section className="insp-section">
              <h3 className="eyebrow">{t("inspector.guard")}</h3>
              <p className="muted">{guard}</p>
            </section>
            {ds ? (
              <section className="insp-section">
                <h3 className="eyebrow">{t("inspector.dataset")}</h3>
                <KeyValue rows={[
                  [t("import.file"), <span key="n" className="selectable">{ds.name}</span>],
                  [t("dataset.rows"), <span key="r" className="num">{formatInteger(ds.n_rows, lang)}</span>],
                  [t("dataset.columns"), <span key="c" className="num">{ds.n_columns}</span>],
                  [t("dataset.rawHash"), <Hash key="h" value={ds.raw_sha256} />],
                  [t("dataset.logicalHash"), <Hash key="l" value={ds.dataset_sha256} />],
                ]} />
              </section>
            ) : (
              <p className="muted">{t("inspector.nothing")}</p>
            )}
            {col && (
              <section className="insp-section">
                <h3 className="eyebrow">{t("inspector.column")}</h3>
                <KeyValue rows={[
                  [t("import.colName"), <span key="n" className="mono selectable">{col.display_name}</span>],
                  [t("inspector.id"), <span key="i" className="mono">{col.id}</span>],
                  [t("inspector.kind"), <Badge key="k" tone="neutral">{col.kind === "numeric" ? t("import.numeric") : t("import.text")}</Badge>],
                  [t("inspector.missing"), <span key="m" className="num">{col.n_missing}</span>],
                ]} />
              </section>
            )}
          </>
        )}
      </div>
    </aside>
  );
}

/* ---------------------------------------------------------------- status bar */

export function StatusBar() {
  const { state, t, bridge, restartEngine } = useStudio();
  const eng = state.engine;
  const label = eng === "ready" ? t("status.ready") : eng === "starting" ? t("status.starting") : eng === "stopped" ? t("status.stopped") : t("status.failed");
  const ds = state.datasets.find((d) => d.dataset_id === state.activeId);
  return (
    <footer className="statusbar">
      <span className="item" role="status">
        <span className={`dot ${eng === "ready" ? "ok" : eng === "starting" ? "busy" : "bad"}`} aria-hidden />
        {t("status.engine")}: {label}
        {(eng === "stopped" || eng === "failed") && (
          <button type="button" className="link-btn" onClick={() => void restartEngine()}>{t("status.restart")}</button>
        )}
      </span>
      <span className="item">{ds ? ds.name : t("status.noDataset")}</span>
      {state.running && <span className="item"><span className="dot busy" aria-hidden /> {t("preview.running")}</span>}
      <span className="push item faint">{bridge.kind === "none" ? t("status.noBridge") : bridge.kind === "dev" ? t("status.devBridge") : t("status.local")}</span>
      <span className="item faint">{state.persistent ? "" : t("status.persistenceOff")}</span>
      <span className="item faint mono">{state.hello ? `axiom ${state.hello.axiom_version}` : ""}</span>
    </footer>
  );
}

/* ---------------------------------------------------------------- command palette */

interface Command { id: string; label: string; group: string; icon: ReactNode; run: () => void; hint?: string }

export function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  return open ? <PaletteInner onClose={onClose} /> : null;
}

function PaletteInner({ onClose }: { onClose: () => void }) {
  const api = useStudio();
  const { t, go, openCsv, openSample, setSettings, state } = api;
  const [query, setQuery] = useState("");
  const [index, setIndex] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    input.current?.focus();
  }, []);
  const commands = useMemo<Command[]>(() => {
    const goTo = (screen: Screen, icon: ReactNode, combo?: string): Command => ({ id: `go-${screen}`, label: `${t("palette.go")} ${t(NAV_LABEL[screen])}`, group: t("palette.go"), icon, run: () => go(screen), hint: combo });
    return [
      goTo("overview", <House size={15} aria-hidden />, `${modKey}1`),
      goTo("dataset", <Table2 size={15} aria-hidden />, `${modKey}2`),
      goTo("builder", <SlidersHorizontal size={15} aria-hidden />, `${modKey}3`),
      goTo("results", <BarChart3 size={15} aria-hidden />, `${modKey}4`),
      goTo("passports", <ShieldCheck size={15} aria-hidden />, `${modKey}5`),
      goTo("settings", <SettingsIcon size={15} aria-hidden />, `${modKey},`),
      { id: "open", label: t("palette.openCsv"), group: t("palette.actions"), icon: <FileUp size={15} aria-hidden />, run: () => void openCsv(), hint: `${modKey}O` },
      { id: "sample", label: t("palette.sample"), group: t("palette.actions"), icon: <FlaskConical size={15} aria-hidden />, run: () => void openSample() },
      { id: "new", label: t("palette.newAnalysis"), group: t("palette.actions"), icon: <SlidersHorizontal size={15} aria-hidden />, run: () => go("builder") },
      { id: "theme", label: t("palette.theme"), group: t("palette.actions"), icon: <CommandIcon size={15} aria-hidden />, run: () => void setSettings({ theme: state.settings.theme === "dark" ? "light" : "dark" }) },
      { id: "lang", label: t("palette.language"), group: t("palette.actions"), icon: <CommandIcon size={15} aria-hidden />, run: () => void setSettings({ language: state.settings.language === "en" ? "tr" : "en" }) },
    ];
  }, [t, go, openCsv, openSample, setSettings, state.settings.theme, state.settings.language]);
  const q = query.trim().toLocaleLowerCase(state.settings.language === "tr" ? "tr" : "en");
  const filtered = commands.filter((c) => !q || c.label.toLocaleLowerCase(state.settings.language === "tr" ? "tr" : "en").includes(q));
  const run = (c: Command | undefined) => {
    if (!c) return;
    onClose();
    c.run();
  };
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
