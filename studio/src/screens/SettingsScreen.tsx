import { useEffect } from "react";
import { Badge, Card, KeyValue, Segmented } from "../components/ui";
import { Mark } from "../components/Mark";
import { useStudio } from "../state/studio";

export function SettingsScreen() {
  const { state, t, setSettings, loadEngineStatus, bridge, restartEngine } = useStudio();
  const eng = state.engineStatus;
  useEffect(() => {
    if (state.engine === "ready") void loadEngineStatus();
  }, [state.engine, loadEngineStatus]);
  return (
    <div className="screen settings">
      <div className="screen-head">
        <div>
          <p className="eyebrow">{t("nav.workspace")}</p>
          <h1>{t("settings.title")}</h1>
        </div>
      </div>
      <div className="grid-2">
        <Card title={t("settings.appearance")}>
          <KeyValue rows={[
            [t("settings.theme"), <Segmented key="t" label={t("settings.theme")} value={state.settings.theme} onChange={(v) => void setSettings({ theme: v })} options={[{ value: "dark", label: t("settings.theme.dark") }, { value: "light", label: t("settings.theme.light") }, { value: "system", label: t("settings.theme.system") }]} />],
            [t("settings.language"), <Segmented key="l" label={t("settings.language")} value={state.settings.language} onChange={(v) => void setSettings({ language: v })} options={[{ value: "en", label: "English" }, { value: "tr", label: "Türkçe" }]} />],
          ]} />
        </Card>
        <Card title={t("settings.storage")}>
          <p className="muted">{state.persistent ? t("settings.storageOn") : t("settings.storageOff")}</p>
        </Card>
      </div>
      <Card title={t("settings.engine")} aside={state.engine !== "ready" ? <button type="button" className="link-btn" onClick={() => void restartEngine()}>{t("status.restart")}</button> : <Badge tone="success">{t("status.ready")}</Badge>}>
        <KeyValue rows={[
          [t("settings.version"), <span key="v" className="mono">AXIOM Studio {state.hello?.service_version ?? "—"} · axiom {eng?.axiom_version ?? state.hello?.axiom_version ?? "—"}</span>],
          ["Python", <span key="p" className="mono">{eng ? `${eng.implementation} ${eng.python}` : "—"}</span>],
          [t("passports.os"), <span key="o" className="mono">{eng ? `${eng.os} · ${eng.machine}` : "—"}</span>],
          [t("passports.packages"), <span key="k" className="mono small">{eng ? Object.entries(eng.packages).map(([k, v]) => `${k} ${v}`).join(" · ") : "—"}</span>],
          [t("passports.commit"), <span key="c" className="mono">{eng?.code.commit ? `${eng.code.commit.slice(0, 12)}${eng.code.dirty ? " (+)" : ""}` : "unavailable"}</span>],
          [t("settings.guard"), <span key="g" className="mono small">{state.hello?.guard_policy ?? "—"}</span>],
          [t("settings.planPolicy"), <span key="pp" className="mono small">{state.hello?.plan_policy ?? "—"}</span>],
          ["Bridge", <span key="b" className="mono">{bridge.kind}</span>],
        ]} />
      </Card>
      <div className="grid-2">
        <Card title={t("settings.model")}>
          <div className="row-gap"><Badge tone="warning">{t("ax01.status")}</Badge></div>
          <p className="muted pad-top">{t("settings.modelStatus")}</p>
        </Card>
        <Card title={t("settings.about")}>
          <div className="about">
            <Mark size={40} brushed />
            <div>
              <strong>{t("app.name")}</strong>
              <p className="faint small">{t("app.proposedMark")}</p>
            </div>
          </div>
          <p className="muted small pad-top">{t("settings.licences")}</p>
          <p className="faint small">{t("settings.devNote")}</p>
        </Card>
      </div>
    </div>
  );
}
