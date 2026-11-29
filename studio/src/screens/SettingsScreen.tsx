import { Ax01Controls } from "./Ax01";
import { useEffect, useState, type ReactNode } from "react";
import type { BuildInfo } from "../bridge/types";
import { Mark } from "../components/Mark";
import { SubBrand } from "../components/SubBrand";
import { Badge, KeyValue, Segmented } from "../components/ui";
import { boolOrNull, textOrNull } from "../lib/format";
import { useStudio } from "../state/studio";

function Row({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <div className="set-row">
      <div>
        <div>{label}</div>
        {hint && <div className="hint">{hint}</div>}
      </div>
      <div>{children}</div>
    </div>
  );
}

/** Ordered sections, not cards. */
export function SettingsScreen() {
  const { state, t, setSettings, loadEngineStatus, bridge, restartEngine } = useStudio();
  const eng = state.engineStatus;
  // Outside a source checkout (the packaged app) the Core reports "unavailable" markers, not strings.
  const commit = textOrNull(eng?.code?.commit);
  const [build, setBuild] = useState<BuildInfo | null>(null);
  useEffect(() => {
    let cancelled = false;
    void bridge.buildInfo().then((b) => {
      if (!cancelled) setBuild(b);
    });
    return () => {
      cancelled = true;
    };
  }, [bridge]);
  useEffect(() => {
    if (state.engine === "ready") void loadEngineStatus();
  }, [state.engine, loadEngineStatus]);
  return (
    <div className="screen settings">
      <header className="results-head"><h1>{t("settings.title")}</h1></header>

      <section className="set-section">
        <h2>{t("settings.appearance")}</h2>
        <Row label={t("settings.theme")} hint={t("settings.themeHint")}>
          <Segmented label={t("settings.theme")} value={state.settings.theme} onChange={(v) => void setSettings({ theme: v })} options={[{ value: "dark", label: t("settings.theme.dark") }, { value: "light", label: t("settings.theme.light") }, { value: "system", label: t("settings.theme.system") }]} />
        </Row>
      </section>
      <section className="set-section">
        <h2>{t("settings.section.language")}</h2>
        <Row label={t("settings.language")} hint={t("settings.languageHint")}>
          <Segmented label={t("settings.language")} value={state.settings.language} onChange={(v) => void setSettings({ language: v })} options={[{ value: "en", label: "English" }, { value: "tr", label: "Türkçe" }]} />
        </Row>
      </section>
      <section className="set-section">
        <h2>{t("settings.engine")}</h2>
        <div className="row-gap pad-bottom">
          <SubBrand name="core" size={14} />
          {state.engine === "ready" ? <Badge tone="success">{t("status.ready")}</Badge> : <button type="button" className="link-btn" onClick={() => void restartEngine()}>{t("status.restart")}</button>}
        </div>
        <KeyValue rows={[
          [t("settings.version"), <span key="v" className="mono">AXIOM Studio {state.hello?.service_version ?? "—"} · axiom {eng?.axiom_version ?? state.hello?.axiom_version ?? "—"}</span>],
          ["Python", <span key="p" className="mono">{eng ? `${eng.implementation} ${eng.python}` : "—"}</span>],
          [t("passports.os"), <span key="o" className="mono">{eng ? `${eng.os} · ${eng.machine}` : "—"}</span>],
          [t("passports.packages"), <span key="k" className="mono small">{eng ? Object.entries(eng.packages ?? {}).map(([k, v]) => `${k} ${v}`).join(" · ") : "—"}</span>],
          [t("passports.commit"), <span key="c" className="mono">{commit ? `${commit.slice(0, 12)}${boolOrNull(eng?.code?.dirty) ? " (+)" : ""}` : t("common.unavailable")}</span>],
          [<SubBrand key="g" name="guard" size={13} />, <span key="gv" className="mono small">{state.hello?.guard_policy ?? "—"} · {state.hello?.plan_policy ?? "—"}</span>],
          ["Bridge", <span key="b" className="mono">{bridge.kind}</span>],
        ]} />
      </section>
      <section className="set-section">
        <h2><SubBrand name="ax01" size={14} /></h2>
        <p className="muted pad-bottom">{t("settings.modelStatus")}</p>
        <Row label={t("settings.ax01Auto")} hint={t("settings.ax01AutoHint")}>
          <Segmented label={t("settings.ax01Auto")} value={state.settings.ax01_autoload ? "on" : "off"} onChange={(v) => void setSettings({ ax01_autoload: v === "on" })} options={[{ value: "on", label: t("common.on") }, { value: "off", label: t("common.off") }]} />
        </Row>
        <Ax01Controls bare />
      </section>
      <section className="set-section">
        <h2>{t("insights.title")}</h2>
        <Row label={t("settings.insights")} hint={t("settings.insightsHint")}>
          <Segmented label={t("settings.insights")} value={state.settings.insights_enabled ? "on" : "off"} onChange={(v) => void setSettings({ insights_enabled: v === "on" })} options={[{ value: "on", label: t("common.on") }, { value: "off", label: t("common.off") }]} />
        </Row>
        <Row label={t("settings.insightsAuto")} hint={t("settings.insightsAutoHint")}>
          <Segmented label={t("settings.insightsAuto")} value={state.settings.insights_auto_model ? "on" : "off"} onChange={(v) => void setSettings({ insights_auto_model: v === "on" })} options={[{ value: "on", label: t("common.on") }, { value: "off", label: t("common.off") }]} />
        </Row>
      </section>
      <section className="set-section">
        <h2>{t("settings.storage")}</h2>
        <p className="muted">{state.persistent ? t("settings.storageOn") : t("settings.storageOff")}</p>
      </section>
      <section className="set-section">
        <h2>{t("settings.about")}</h2>
        <div className="about">
          <Mark size={30} title="AXIOM" />
          <div>
            <strong>{t("app.name")}</strong>
            <p className="faint small">{t("app.proposedMark")}</p>
          </div>
        </div>
        {build && (
          <KeyValue
            rows={[
              [t("settings.build"), <span key="b" className="mono small">{build.app_version} · {(build.source_commit ?? "").slice(0, 12)}{build.source_dirty ? " (+)" : ""} · {build.built_utc}</span>],
              [t("settings.buildSigning"), <span key="s" className="small">{build.signing}</span>],
              [t("settings.buildIntro"), <span key="i" className="mono small">{(build.intro_video_sha256 ?? "").slice(0, 16)}…</span>],
            ]}
          />
        )}
        <p className="muted small pad-top">{t("settings.licences")}</p>
        <p className="faint small">{t("settings.devNote")}</p>
      </section>
    </div>
  );
}
