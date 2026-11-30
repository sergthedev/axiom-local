import { Cpu } from "lucide-react";
import { useEffect, useState } from "react";
import { maybeTranslate } from "../i18n";
import { formatSeconds } from "../lib/format";
import { useStudio } from "../state/studio";
import type { Ax01State } from "../bridge/types";

export type Ax01Tone = "neutral" | "success" | "warning" | "error" | "info";

/** The tone of a real AX-01 state (`ax01_status`). Working is "info": it is neither an error nor idle. */
export function ax01Tone(state: Ax01State | undefined, working = false): Ax01Tone {
  if (working) return "info";
  switch (state) {
    case "ready":
      return "success";
    case "busy":
      return "info";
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

export interface Ax01Activity {
  /** The service state, exactly as `ax01_status` reported it. */
  state: Ax01State | undefined;
  /** A request this interface dispatched and is still waiting for, or a busy worker. */
  working: boolean;
  /** What the request is for, when this interface dispatched it. */
  kind: "planning" | "insight" | null;
  /** Monotonic start of the dispatched request (performance.now), for an honest elapsed time that a clock change cannot bend. */
  since: number | null;
  /** The label without any time: what assistive technology announces. */
  label: string;
  tone: Ax01Tone;
  /** A state in which something is happening (load, verify, install, unload, or a request). */
  pending: boolean;
}

/**
 * One reading of AX-01 for every place that shows it. It joins the service state with the request this
 * interface has actually dispatched: a request in flight is "Working", even in the moment before the
 * service's next status reply says "busy". Nothing is estimated: there is no progress, only elapsed time.
 */
export function useAx01Activity(): Ax01Activity {
  const { state, t } = useStudio();
  const s = state.ax01?.state;
  const act = state.ax01Activity;
  const working = !!act || s === "busy";
  const kind = act?.kind ?? null;
  const lang = state.settings.language;
  const base = s ? (maybeTranslate(lang, `ax01.s.${s}`) ?? String(s)) : t("ax01.s.unknown");
  const label = working ? `${t("ax01.s.busy")} · ${t(kind === "insight" ? "ax01.activity.insight" : kind === "planning" ? "ax01.activity.planning" : "ax01.activity.request")}` : base;
  const pending = working || s === "loading" || s === "verifying" || s === "installing" || s === "unloading";
  return { state: s, working, kind, since: act?.since ?? null, label, tone: ax01Tone(s, working), pending };
}

/** Seconds since `since`, refreshed a few times a second while it runs; null when nothing runs. */
export function useElapsed(since: number | null): number | null {
  const [now, setNow] = useState(() => performance.now());
  useEffect(() => {
    if (since === null) return;
    const timer = window.setInterval(() => setNow(performance.now()), 200);
    return () => window.clearInterval(timer);
  }, [since]);
  return since === null ? null : Math.max(0, (now - since) / 1000);
}

/**
 * The AX-01 status pill: the real state, a motion cue only while something is happening (a static dot
 * under reduced motion), and the elapsed time of a dispatched request. Only one instance per screen
 * should `announce` (a polite live region that speaks state changes, never the ticking time).
 */
export function Ax01StatusPill({ announce = false, compact = false, prefix }: { announce?: boolean; compact?: boolean; prefix?: string }) {
  const { state } = useStudio();
  const a = useAx01Activity();
  const elapsed = useElapsed(a.working ? a.since : null);
  const lang = state.settings.language;
  return (
    <span className={`ax01-status badge badge-${a.tone}${compact ? " compact" : ""}`} data-state={a.working ? "working" : (a.state ?? "unknown")}>
      {a.pending ? (
        <span className="ax01-motion" aria-hidden>
          <span className="spinner" />
          <span className="static-dot" />
        </span>
      ) : (
        <Cpu size={12} aria-hidden />
      )}
      <span>{prefix ? `${prefix} · ` : ""}{a.label}</span>
      {elapsed !== null && <span className="ax01-elapsed num" aria-hidden>{formatSeconds(elapsed, lang)}</span>}
      {announce && <span className="sr-only" role="status" aria-live="polite">{prefix ? `${prefix}: ` : ""}{a.label}</span>}
    </span>
  );
}
