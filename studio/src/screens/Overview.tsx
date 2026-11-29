import { ArrowRight, Cpu, FileUp, FlaskConical, ListChecks, ScanSearch, TriangleAlert } from "lucide-react";
import { Mark } from "../components/Mark";
import { Badge, Button, Card, EmptyState, Kbd } from "../components/ui";
import { formatDateTime, formatInteger, modKey, shortHash } from "../lib/format";
import { useStudio } from "../state/studio";

export function Overview() {
  const { state, bridge, t, openCsv, openSample, openRecent } = useStudio();
  const lang = state.settings.language;
  const ready = state.engine === "ready";
  const ax = state.hello?.modes.ax01;
  return (
    <div className="screen overview">
      <section className="hero">
        <div className="hero-mark" aria-hidden>
          <Mark size={92} brushed />
        </div>
        <div className="hero-copy">
          <p className="eyebrow">{t("welcome.title")}</p>
          <h1 className="hero-title">{t("welcome.headline")}</h1>
          <p className="lede">{t("welcome.lede")}</p>
          <div className="hero-actions">
            <Button variant="primary" icon={<FileUp size={15} aria-hidden />} disabled={!ready || bridge.kind === "none"} onClick={() => void openCsv()}>
              {t("welcome.open")}
            </Button>
            <Button icon={<FlaskConical size={15} aria-hidden />} disabled={!ready || bridge.kind === "none"} onClick={() => void openSample()}>
              {t("welcome.sample")}
            </Button>
            <span className="faint hero-hint">
              <Kbd>{modKey}</Kbd> <Kbd>O</Kbd> · {t("welcome.openHint")}
            </span>
          </div>
          <p className="faint small">{t("welcome.sampleHint")}</p>
          {bridge.kind === "none" && (
            <p className="inline-alert" role="alert">
              <TriangleAlert size={14} aria-hidden /> {t("welcome.noBridge")}
            </p>
          )}
        </div>
      </section>

      <div className="grid-2">
        <Card title={t("welcome.recent")} aside={state.recent.length ? <span className="faint">{state.recent.length}</span> : null}>
          {state.recent.length === 0 ? (
            <EmptyState icon={<ListChecks size={20} />} title={t("welcome.recentEmpty")} hint={state.persistent ? undefined : t("welcome.recentUnsaved")} />
          ) : (
            <ul className="recent">
              {state.recent.slice(0, 8).map((item) => (
                <li key={item.result_sha256}>
                  <button type="button" className="recent-item" onClick={() => void openRecent(item)}>
                    <ScanSearch size={16} aria-hidden className="muted" />
                    <span className="recent-main">
                      <span className="recent-title">
                        {t(`op.${item.operation}` as "op.inspect")} · {item.dataset_name}
                      </span>
                      <span className="faint small">
                        {formatDateTime(item.created_utc, lang)} · {t("common.rows", { n: formatInteger(item.n_rows, lang) })} · <span className="mono">{shortHash(item.result_sha256).slice(0, 10)}</span>
                      </span>
                    </span>
                    <ArrowRight size={14} aria-hidden className="faint" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title={t("welcome.modes")}>
          <ul className="modes">
            <li>
              <span className="mode-name">{t("mode.manual")}</span>
              <span className="muted">{t("mode.manual.desc")}</span>
              <Badge tone="success">{t("mode.available")}</Badge>
            </li>
            <li>
              <span className="mode-name">{t("mode.rules")}</span>
              <span className="muted">{t("mode.rules.desc")}</span>
              <Badge tone="success">{t("mode.available")}</Badge>
            </li>
            <li>
              <span className="mode-name">
                <Cpu size={13} aria-hidden /> {t("mode.ax01")}
              </span>
              <span className="muted">{t("mode.ax01.desc")}</span>
              <Badge tone="warning">{ax?.state === "available" ? t("mode.available") : t("mode.unavailable")}</Badge>
            </li>
          </ul>
        </Card>
      </div>
    </div>
  );
}
