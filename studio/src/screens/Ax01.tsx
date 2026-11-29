import { Cpu, HardDrive, Power, PowerOff, Square, Trash2, TriangleAlert } from "lucide-react";
import { Badge, Button, Field, Hash, KeyValue } from "../components/ui";
import { SubBrand } from "../components/SubBrand";
import { maybeTranslate } from "../i18n";
import type { Ax01Metrics, Ax01State, Ax01Status } from "../bridge/types";
import { useStudio } from "../state/studio";
import { formatInteger } from "../lib/format";

type Tone = "neutral" | "success" | "warning" | "error" | "info";

export function ax01Tone(state: Ax01State | undefined): Tone {
  switch (state) {
    case "ready":
    case "busy":
      return "success";
    case "error":
      return "error";
    case "loading":
    case "verifying":
    case "installing":
    case "unloading":
      return "info";
    default:
      return "warning";
  }
}

export function useAx01Label() {
  const { state, t } = useStudio();
  const s = state.ax01?.state;
  return { state: s, label: s ? (maybeTranslate(state.settings.language, `ax01.s.${s}`) ?? String(s)) : t("ax01.s.unknown"), tone: ax01Tone(s) };
}

const gb = (bytes: number | null | undefined) => (bytes == null ? "—" : `${(bytes / 1e9).toFixed(2)} GB`);

function Metrics({ m }: { m: Ax01Metrics }) {
  const { t } = useStudio();
  return (
    <KeyValue
      rows={[
        [t("ax01.m.status"), <span key="s" className="mono">{m.status}</span>],
        [t("ax01.m.latency"), <span key="l" className="mono">{m.wall_ms != null ? `${formatInteger(Math.round(m.wall_ms), "en")} ms` : "—"}</span>],
        [t("ax01.m.tokens"), <span key="t" className="mono">{m.prompt_tokens ?? "—"} → {m.generation_tokens ?? "—"} {m.finish_reason ? `(${m.finish_reason})` : ""}</span>],
        [t("ax01.m.speed"), <span key="p" className="mono">{m.generation_tps != null ? `${m.generation_tps.toFixed(1)} tok/s` : "—"}</span>],
        [t("ax01.m.mlxPeak"), <span key="m" className="mono">{gb(m.mlx_peak_bytes)}</span>],
        [t("ax01.m.rssPeak"), <span key="r" className="mono">{m.rss_peak_gb != null ? `${m.rss_peak_gb.toFixed(2)} GB` : "—"}</span>],
      ]}
    />
  );
}

/** Explains the real state and offers only the actions that make sense in it. */
export function Ax01Controls({ compact = false, bare = false }: { compact?: boolean; bare?: boolean }) {
  const { state, t, ax01Install, ax01Remove, ax01Load, ax01Unload } = useStudio();
  const ax = state.ax01;
  const { label, tone } = useAx01Label();
  if (!ax) return <p className="muted">{t("ax01.s.unknown")}</p>;
  const working = ["installing", "verifying", "loading", "unloading"].includes(ax.state);
  const err = ax.error;
  return (
    <div className="ax01">
      <div className="ax01-head">
        {!bare && <SubBrand name="ax01" size={15} />}
        <Badge tone={tone} icon={working ? <span className="spinner" aria-hidden /> : undefined}>{label}</Badge>
      </div>
      <p className="muted" role="status">
        {(maybeTranslate(state.settings.language, `ax01.d.${ax.state}`) ?? "")}
        {ax.phase ? ` ${ax.phase}.` : ""}
      </p>
      {err && (
        <p className="inline-alert" role="alert">
          <TriangleAlert size={14} aria-hidden />
          <span>
            {maybeTranslate(state.settings.language, `ax01.err.${err.code.split(":")[0]}`) ?? err.message}{" "}
            <span className="mono faint small">{err.code}</span>
          </span>
        </p>
      )}
      <div className="row-gap wrap">
        {(ax.state === "not_installed" || ax.state === "error" || ax.state === "installed") && (
          <Button size="sm" icon={<HardDrive size={14} aria-hidden />} onClick={() => void ax01Install()}>
            {t("ax01.install")}
          </Button>
        )}
        {(ax.state === "installed" || (ax.state === "error" && ax.pack)) && (
          <Button size="sm" variant="primary" icon={<Power size={14} aria-hidden />} onClick={() => void ax01Load()}>
            {t("ax01.load")}
          </Button>
        )}
        {(ax.state === "ready" || ax.state === "busy") && (
          <Button size="sm" icon={<PowerOff size={14} aria-hidden />} disabled={ax.state === "busy"} onClick={() => void ax01Unload()}>
            {t("ax01.unload")}
          </Button>
        )}
        {ax.pack && ax.state !== "ready" && ax.state !== "busy" && !working && (
          <Button size="sm" variant="ghost" icon={<Trash2 size={14} aria-hidden />} onClick={() => void ax01Remove()}>
            {t("ax01.remove")}
          </Button>
        )}
      </div>
      {ax.pack && (
        <KeyValue
          rows={[
            [t("ax01.pack"), <span key="p" className="mono small">{ax.pack.pack_id} {ax.pack.pack_version}</span>],
            [t("ax01.model"), <span key="m" className="mono small">{ax.pack.model?.repo_id} @ {(ax.pack.model?.revision ?? "").slice(0, 10)}</span>],
            [t("ax01.adapter"), <Hash key="a" value={ax.pack.adapter?.sha256 ?? ""} label={t("ax01.adapter")} />],
            [t("ax01.runtime"), <span key="r" className="mono small">{Object.entries(ax.pack.runtime?.packages ?? {}).map(([k, v]) => `${k} ${v}`).join(" · ")}</span>],
            [t("ax01.decoding"), <span key="d" className="mono small">{ax.pack.decoding?.sampler} · ≤{ax.pack.decoding?.max_new_tokens} · {ax.pack.prompt?.version}</span>],
          ]}
        />
      )}
      {ax.verification && (
        <>
          <h3 className="pad-top">{t("ax01.verified")}</h3>
          <ul className="contract">
            <li>{t("ax01.v.files", { n: ax.verification.files_hashed, size: gb(ax.verification.bytes_hashed) })}</li>
            <li>{t("ax01.v.worker", { protocol: ax.verification.worker_protocol ?? "?", py: ax.verification.worker_python ?? "?" })}</li>
            <li>{t("ax01.v.adapter", { tensors: ax.verification.adapter_tensors ?? "?", params: ax.verification.adapter_parameters ?? "?" })}</li>
            <li>{t("ax01.v.stops", { ids: (ax.verification.stop_token_ids ?? []).join(", ") })}</li>
            <li>{t("ax01.v.noGen")}</li>
          </ul>
        </>
      )}
      {ax.pack?.note && <p className="faint small">{t("ax01.exploratory")}</p>}
      {!compact && ax.last_load && (
        <>
          <h3 className="pad-top">{t("ax01.lastLoad")}</h3>
          <KeyValue
            rows={[
              [t("ax01.m.latency"), <span key="s" className="mono">{ax.last_load.wall_seconds != null ? `${ax.last_load.wall_seconds.toFixed(1)} s` : "—"}</span>],
              [t("ax01.m.mlxActive"), <span key="a" className="mono">{gb(ax.last_load.mlx_active_bytes)}</span>],
              [t("ax01.m.rss"), <span key="r" className="mono">{ax.last_load.rss_gb != null ? `${ax.last_load.rss_gb.toFixed(2)} GB` : "—"}</span>],
            ]}
          />
        </>
      )}
      {!compact && ax.last_request && (
        <>
          <h3 className="pad-top">{t("ax01.lastRequest")}</h3>
          <Metrics m={ax.last_request} />
        </>
      )}
      <p className="faint small pad-top">{t("ax01.limits", { mlx: ax.limits?.mlx_peak_gb ?? 10, rss: ax.limits?.rss_gb ?? 11, swap: ax.limits?.swap_growth_gb ?? 2 })}</p>
    </div>
  );
}

/** The inspector tab: status, identity, and the same controls as Settings. */
export function Ax01Panel() {
  const { t } = useStudio();
  return (
    <div className="ax01-panel">
      <Ax01Controls />
      <p className="faint small pad-top">{t("ax01.schemaOnly")}</p>
      <p className="faint small">{t("ax01.guard")}</p>
    </div>
  );
}

/** The Builder's AX-01 mode: ask a request when the model is ready, otherwise say exactly why not. */
export function Ax01Ask({ request, onRequest, onAsk }: { request: string; onRequest: (v: string) => void; onAsk: () => void }) {
  const { state, t, cancelAx01 } = useStudio();
  const ax = state.ax01;
  const ready = ax?.state === "ready";
  const busy = ax?.state === "busy" || state.reviewing;
  return (
    <div className="ax01-ask">
      {!ready && !busy && (
        <>
          <p className="muted pad-bottom">{t("ax01.askNotReady")}</p>
          <Ax01Controls compact />
        </>
      )}
      {(ready || busy) && (
        <>
          <p className="muted pad-bottom">{t("ax01.lede")}</p>
          <Field label={t("ax01.input")}>
            <textarea className="input textarea" rows={3} value={request} maxLength={2000} placeholder={t("ax01.placeholder")} disabled={busy} onChange={(e) => onRequest(e.target.value)} />
          </Field>
          <div className="action-row">
            <span className="faint small"><Cpu size={12} aria-hidden /> {t("ax01.localOnly")}</span>
            <span className="grow" />
            {busy && (
              <Button size="sm" icon={<Square size={13} aria-hidden />} onClick={() => void cancelAx01()}>
                {t("ax01.cancel")}
              </Button>
            )}
            <Button variant="primary" busy={busy} disabled={!request.trim() || state.running || !ready} onClick={onAsk}>
              {busy ? t("ax01.asking") : t("ax01.ask")}
            </Button>
          </div>
        </>
      )}
    </div>
  );
}

export type { Ax01Status };
