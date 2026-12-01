import { ArrowRight, FileUp, FlaskConical, Grid3x3, Group, Orbit, ScanSearch, Spline, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import type { OperationName } from "../bridge/types";
import { Button } from "../components/ui";
import { Kbd } from "../components/ui";
import { formatDateTime, formatInteger, modKey, shortHash } from "../lib/format";
import { useStudio } from "../state/studio";

const OP_ICON: Record<OperationName, ReactNode> = {
  inspect: <ScanSearch size={15} aria-hidden className="faint" />,
  relate: <Spline size={15} aria-hidden className="faint" />,
  compare: <Group size={15} aria-hidden className="faint" />,
  cluster: <Orbit size={15} aria-hidden className="faint" />,
  corr_matrix: <Grid3x3 size={15} aria-hidden className="faint" />,
};

/** Editorial welcome: one dominant action, one quiet secondary, real history underneath. */
export function Overview() {
  const { state, bridge, t, openCsv, openSample, openRecent } = useStudio();
  const lang = state.settings.language;
  const off = state.engine !== "ready" || bridge.kind === "none";
  // A returning person resumes in one click; a first run keeps the editorial welcome.
  const latest = state.recent[0];
  return (
    <div className="screen overview">
      <header className="welcome">
        <h1>{latest ? t("welcome.back") : t("welcome.headline")}</h1>
        <p className="lede">{latest ? t("welcome.backLede") : t("welcome.lede")}</p>
        {latest && (
          <div className="welcome-continue">
            <Button variant="primary" icon={<ArrowRight size={15} aria-hidden />} onClick={() => void openRecent(latest)}>
              {t("welcome.continue")}: {t(`op.${latest.operation}` as "op.inspect")} · {latest.dataset_name}
            </Button>
          </div>
        )}
      </header>

      <button type="button" className="dropzone" disabled={off} onClick={() => void openCsv()}>
        <span className="drop-icon" aria-hidden><FileUp size={22} /></span>
        <span>
          <span className="drop-title">{t("welcome.dropTitle")}</span>
          <br />
          <span className="drop-hint">{t("welcome.dropHint")}</span>
        </span>
        <span className="drop-kbd"><Kbd>{modKey}</Kbd><Kbd>O</Kbd></span>
      </button>
      <button type="button" className="sample-link" disabled={off} onClick={() => void openSample()}>
        <FlaskConical size={14} aria-hidden /> {t("welcome.sampleLink")} <small>· {t("welcome.sampleHint")}</small>
      </button>
      {bridge.kind === "none" && (
        <p className="inline-alert bad" role="alert"><TriangleAlert size={14} aria-hidden /> {t("welcome.noBridge")}</p>
      )}

      <section className="recents" aria-label={t("welcome.recent")}>
        <h2>{t("welcome.recent")}</h2>
        {state.recent.length === 0 ? (
          <p className="empty-line">{state.persistent ? t("welcome.recentEmpty") : `${t("welcome.recentEmpty")} ${t("welcome.recentUnsaved")}`}</p>
        ) : (
          <ul className="recent">
            {state.recent.slice(0, 6).map((item) => (
              <li key={item.result_sha256}>
                <button type="button" className="recent-item" onClick={() => void openRecent(item)}>
                  {OP_ICON[item.operation as OperationName] ?? <ScanSearch size={15} aria-hidden className="faint" />}
                  <span className="recent-main">
                    <span className="recent-title">{t(`op.${item.operation}` as "op.inspect")} · {item.dataset_name}</span>
                    <span className="faint small">{t("common.rows", { n: formatInteger(item.n_rows, lang) })} · <span className="mono">{shortHash(item.result_sha256).slice(0, 10)}</span></span>
                  </span>
                  <span className="faint small">{formatDateTime(item.created_utc, lang)}</span>
                  <ArrowRight size={14} aria-hidden className="faint" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
