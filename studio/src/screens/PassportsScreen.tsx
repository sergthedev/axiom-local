import { Download, Play, ShieldCheck } from "lucide-react";
import { useState } from "react";
import type { Check, PassportPayload } from "../bridge/types";
import { Badge, Button, Card, EmptyState, Hash, KeyValue, StatusBadge } from "../components/ui";
import { formatDateTime } from "../lib/format";
import { maybeTranslate } from "../i18n";
import { useStudio } from "../state/studio";

interface Opened {
  passport_sha256: string;
  identity: Record<string, string>;
  environment: PassportPayload["environment"];
  verification: Check[];
  integrity: Check[];
  problems: string[];
}

export function PassportsScreen() {
  const { state, t, createPassport, replayPassport, exportArtifact, openSavedPassport, go } = useStudio();
  const lang = state.settings.language;
  const analysis = state.analyses.find((a) => a.analysis_id === state.currentId) ?? state.analyses[0];
  const [opened, setOpened] = useState<Opened | null>(null);
  const [replaying, setReplaying] = useState(false);
  const saved = state.recent.filter((r) => r.passport_sha256);
  const passport = analysis?.passport ?? null;

  return (
    <div className="screen passports">
      <div className="screen-head">
        <div>
          <p className="eyebrow">{t("nav.passports")}</p>
          <h1>{t("passports.title")}</h1>
          <p className="lede">{t("passports.lede")}</p>
        </div>
      </div>

      {passport && analysis ? (
        <>
          <Card
            title={<span className="selectable">{t(`op.${analysis.operation}` as "op.inspect")} · {analysis.dataset_name}</span>}
            aside={
              <div className="row-gap">
                <Button icon={<Download size={14} aria-hidden />} onClick={() => void exportArtifact(analysis.analysis_id, "passport")}>{t("passports.export")}</Button>
                <Button icon={<Play size={14} aria-hidden />} busy={replaying} onClick={async () => { setReplaying(true); await replayPassport(analysis.analysis_id); setReplaying(false); }}>
                  {replaying ? t("passports.replaying") : t("passports.replay")}
                </Button>
              </div>
            }
          >
            <p className={`inline-alert ${passport.matches_confirmed_result ? "ok" : ""}`} role="status">
              <ShieldCheck size={14} aria-hidden /> {passport.matches_confirmed_result ? t("passports.matches") : t("passports.mismatch")}
            </p>
            <Identity identity={passport.identity} passportHash={passport.passport_sha256} />
          </Card>

          {passport.replays.length > 0 && (
            <Card title={t("passports.verdict")}>
              {passport.replays.slice().reverse().map((r, i) => (
                <div key={i} className="replay">
                  <div className="row-gap">
                    <Badge tone={r.verdict === "exact_match" || r.verdict === "numeric_agreement" ? "success" : "error"}>{maybeTranslate(lang, `verdict.${r.verdict}`) ?? r.verdict}</Badge>
                    <span className="faint small">{formatDateTime(r.ran_utc, lang)} · {r.environment_status ?? ""}</span>
                  </div>
                  <ChecksTable checks={r.checks} />
                </div>
              ))}
            </Card>
          )}

          <div className="grid-2">
            <Card title={t("passports.verification")}>
              <ChecksTable checks={passport.verification} />
              <p className="faint small pad-top">{t("passports.notVerified")}</p>
            </Card>
            <Card title={t("passports.integrity")}>
              <ChecksTable checks={passport.integrity} />
              <p className="faint small pad-top">{t("passports.notAuth")}</p>
            </Card>
          </div>
          <div className="grid-2">
            <Card title={t("passports.environment")}><Environment env={passport.environment} /></Card>
            <Card title={t("passports.execution")}>
              <KeyValue rows={[
                ["mode", <span key="m" className="mono">{passport.execution.mode ?? ""}</span>],
                ["workspace", <span key="w" className="muted">{passport.execution.workspace ?? ""}</span>],
                ...Object.entries(passport.execution.timing_seconds ?? {}).map(([k, v]) => [k, <span key={k} className="mono num">{v.toFixed(4)} s</span>] as [string, React.ReactNode]),
              ]} />
            </Card>
          </div>
        </>
      ) : (
        <Card>
          <EmptyState
            icon={<ShieldCheck size={22} />}
            title={t("passports.none")}
            hint={t("passports.noneHint")}
            action={analysis ? <Button variant="primary" disabled={analysis.provenance !== "executed"} onClick={() => void createPassport(analysis.analysis_id)}>{t("results.passport")}</Button> : <Button onClick={() => go("builder")}>{t("nav.builder")}</Button>}
          />
        </Card>
      )}

      <Card title={t("passports.history")}>
        {saved.length === 0 ? (
          <p className="muted">{t("passports.historyEmpty")}</p>
        ) : (
          <ul className="recent">
            {saved.map((s) => (
              <li key={s.passport_sha256}>
                <button type="button" className="recent-item" onClick={async () => { const o = (await openSavedPassport(s.passport_sha256!)) as Opened | null; if (o) setOpened(o); }}>
                  <ShieldCheck size={16} aria-hidden className="muted" />
                  <span className="recent-main">
                    <span className="recent-title">{t(`op.${s.operation}` as "op.inspect")} · {s.dataset_name}</span>
                    <span className="faint small">{formatDateTime(s.created_utc, lang)} · <span className="mono">{s.passport_sha256!.slice(0, 12)}</span></span>
                  </span>
                  <span className="faint small">{t("passports.open")}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
        {opened && (
          <div className="opened pad-top">
            <Identity identity={opened.identity} passportHash={opened.passport_sha256} />
            <ChecksTable checks={opened.integrity} />
            {opened.problems.length > 0 && <p className="inline-alert" role="alert">{opened.problems.join("; ")}</p>}
            <p className="faint small pad-top">{t("passports.notAuth")}</p>
          </div>
        )}
      </Card>
    </div>
  );
}

function Identity({ identity, passportHash }: { identity: Record<string, string>; passportHash: string }) {
  const { t } = useStudio();
  const hashes: [string, string][] = [
    ["passport_sha256", passportHash],
    ["raw_sha256", identity.raw_sha256 ?? ""],
    ["dataset_sha256", identity.dataset_sha256 ?? ""],
    ["plan_sha256", identity.plan_sha256 ?? ""],
    ["result_sha256", identity.result_sha256 ?? ""],
  ];
  return (
    <div className="pad-top">
      <h3 className="pad-bottom">{t("passports.identity")}</h3>
      <KeyValue rows={hashes.map(([k, v]) => [<span key={k} className="mono small">{k}</span>, <Hash key={`${k}h`} value={v} label={k} />])} />
    </div>
  );
}

function Environment({ env }: { env: PassportPayload["environment"] }) {
  const { t } = useStudio();
  return (
    <KeyValue rows={[
      [t("passports.python"), <span key="p" className="mono">{env.python}</span>],
      [t("passports.os"), <span key="o" className="mono">{env.os} · {env.machine}</span>],
      [t("passports.commit"), <span key="c" className="mono">{env.code.commit ? env.code.commit.slice(0, 12) : "unavailable"}</span>],
      [t("passports.dirty"), <span key="d">{env.code.dirty === null ? "unavailable" : env.code.dirty ? t("common.yes") : t("common.no")}</span>],
      [t("passports.packages"), <span key="k" className="mono small">{Object.entries(env.packages).map(([k, v]) => `${k} ${v}`).join(" · ")}</span>],
    ]} />
  );
}

function ChecksTable({ checks }: { checks: Check[] }) {
  return (
    <ul className="checks">
      {checks.map((c) => (
        <li key={c.id}>
          <StatusBadge status={c.status} />
          <span className="check-text">
            <span className="mono small">{c.id}</span>
            <span className="muted small">{c.detail}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}
