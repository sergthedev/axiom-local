import { startTransition, useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { CommandPalette, InspectorPanel, NavPanel, StatusBar, TitleBar } from "./components/Shell";
import { ScreenBoundary } from "./components/ScreenBoundary";
import { NoticeStack } from "./components/ui";
import { Intro } from "./intro/Intro";
import { BuilderScreen } from "./screens/BuilderScreen";
import { DatasetScreen } from "./screens/DatasetScreen";
import { Overview } from "./screens/Overview";
import { PassportsScreen } from "./screens/PassportsScreen";
import { ResultsScreen } from "./screens/ResultsScreen";
import { SettingsScreen } from "./screens/SettingsScreen";
import { useStudio, type Screen } from "./state/studio";
import { isMac } from "./lib/format";
import { mark, probeActive } from "./perf/frameProbe";
import { reportProbe } from "./perf/native";
import { runSelfTest } from "./selftest/runner";
import { selfTestConfig, selfTestReport } from "./selftest/native";
import { useWidth } from "./lib/useWidth";

const SCREENS: Record<Screen, () => React.JSX.Element> = {
  overview: Overview,
  dataset: DatasetScreen,
  builder: BuilderScreen,
  results: ResultsScreen,
  passports: PassportsScreen,
  settings: SettingsScreen,
};

function useTheme() {
  const { state } = useStudio();
  const { theme, language } = state.settings;
  useEffect(() => {
    const apply = () => {
      const dark = theme === "system" ? window.matchMedia("(prefers-color-scheme: dark)").matches : theme === "dark";
      document.documentElement.dataset.theme = dark ? "dark" : "light";
    };
    apply();
    if (theme !== "system") return;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    mq.addEventListener("change", apply);
    return () => mq.removeEventListener("change", apply);
  }, [theme]);
  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);
}

export function App({ skipIntro = false, introFreezeMs }: { skipIntro?: boolean; introFreezeMs?: number }) {
  const api = useStudio();
  const { state, go, openCsv, setSettings, markIntroDone, t } = api;
  const [intro, setIntro] = useState(!skipIntro);
  const [introFinished, setIntroFinished] = useState(skipIntro);
  // The heavy workspace mounts only once the intro's mark has landed (the rest of the intro is compositor-only).
  const [workspace, setWorkspace] = useState(skipIntro);
  useEffect(() => {
    if (skipIntro) markIntroDone();
  }, [skipIntro, markIntroDone]);
  const [palette, setPalette] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const width = useWidth();
  useTheme();
  const settleIntro = useCallback(() => {
    mark("workspace_requested");
    startTransition(() => setWorkspace(true));
  }, []);
  useLayoutEffect(() => {
    if (!workspace) return;
    mark("workspace_committed");
    const raf = window.requestAnimationFrame(() => mark("workspace_first_frame"));
    return () => window.cancelAnimationFrame(raf);
  }, [workspace]);
  const finishIntro = useCallback(() => {
    setWorkspace(true);
    setIntro(false);
    setIntroFinished(true);
    markIntroDone();
    if (probeActive()) window.setTimeout(() => void reportProbe(), 1500);
  }, [markIntroDone]);
  useEffect(() => {
    if (state.engine === "ready") mark("engine_ready");
  }, [state.engine]);
  // Native self-test (diagnostic; only when the person started the app with AXIOM_STUDIO_SELFTEST_OUT): runs once,
  // after the intro has handed over.
  const apiRef = useRef(api);
  useEffect(() => {
    apiRef.current = api;
  });
  useEffect(() => {
    if (!introFinished) return;
    let cancelled = false;
    void (async () => {
      const cfg = await selfTestConfig();
      if (!cfg.enabled || cancelled) return;
      await selfTestReport(await runSelfTest(() => apiRef.current, cfg.mode));
    })();
    return () => {
      cancelled = true;
    };
  }, [introFinished]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const mod = isMac ? e.metaKey : e.ctrlKey;
      if (!mod || !e.isTrusted) return;
      const key = e.code.startsWith("Key") ? e.code.slice(3).toLowerCase() : e.code.startsWith("Digit") ? e.code.slice(5) : e.key;
      if (key === "k") { e.preventDefault(); setPalette((p) => !p); }
      else if (key === "o") { e.preventDefault(); void openCsv(); }
      else if (key === "b" && e.altKey) { e.preventDefault(); void setSettings({ inspector_collapsed: !state.settings.inspector_collapsed }); }
      else if (key === "b") { e.preventDefault(); void setSettings({ left_collapsed: !state.settings.left_collapsed }); }
      else if (e.code === "Comma") { e.preventDefault(); go("settings"); }
      else if (["1", "2", "3", "4", "5"].includes(key)) {
        e.preventDefault();
        go((["overview", "dataset", "builder", "results", "passports"] as const)[Number(key) - 1]!);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [go, openCsv, setSettings, state.settings.left_collapsed, state.settings.inspector_collapsed]);

  const Current = SCREENS[state.screen];
  return (
    <>
      {workspace && (
      <div className="app" data-screen={state.screen}>
        <div className="backdrop" aria-hidden>
          <svg className="arc" viewBox="0 0 1600 900" preserveAspectRatio="none">
            <path d="M -120 1010 C 380 820 1010 330 1720 -80" fill="none" stroke="var(--arc)" strokeWidth="1.5" />
            <path d="M -120 1010 C 380 820 1010 330 1720 -80" fill="none" stroke="var(--arc)" strokeWidth="26" opacity="0.18" />
          </svg>
          <div className="grain" />
        </div>
        <TitleBar onPalette={() => setPalette(true)} width={width} onDrawer={() => setDrawer((d) => !d)} />
        <div className="workspace">
          <NavPanel width={width} />
          <main className="panel solid main" aria-label={t("app.name")}>
            <div className="scroll" id="main-scroll" key={state.screen}>
              <ScreenBoundary resetKey={state.screen} title={t("err.screen.title")} hint={t("err.screen.hint")} action={t("err.screen.action")} onAction={() => go("overview")}>
                <Current />
              </ScreenBoundary>
            </div>
          </main>
          <InspectorPanel width={width} drawerOpen={drawer} onClose={() => setDrawer(false)} />
        </div>
        <StatusBar />
        {state.dragOver && <div className="drop-overlay" role="presentation">{t("welcome.drop")}</div>}
        <NoticeStack />
        <CommandPalette open={palette} onClose={() => setPalette(false)} />
      </div>
      )}
      {intro && <Intro onDone={finishIntro} onSettled={settleIntro} freezeAtMs={introFreezeMs} />}
    </>
  );
}
