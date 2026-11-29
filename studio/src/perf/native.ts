import { invoke } from "@tauri-apps/api/core";
import { buildReport, mark, probeActive, startProbe } from "./frameProbe";

/**
 * Starts the frame probe only when the desktop shell says a measurement run was requested
 * (`AXIOM_STUDIO_PERF_OUT` set by the person starting the app). A normal launch returns false.
 */
export async function maybeStartProbe(): Promise<boolean> {
  if (typeof window === "undefined" || !("__TAURI_INTERNALS__" in window)) return false;
  try {
    
    const cfg = await invoke<{ enabled: boolean; process_start_epoch_ms: number }>("perf_config");
    if (!cfg.enabled) return false;
    startProbe();
    mark("probe_started");
    (window as unknown as { __axiomProcessStart?: number }).__axiomProcessStart = cfg.process_start_epoch_ms;
    return true;
  } catch {
    return false;
  }
}

/** Send the finished report to the shell (which writes it to the requested file). */
export async function reportProbe(extra: Record<string, number> = {}): Promise<void> {
  if (!probeActive()) return;
  const startEpoch = (window as unknown as { __axiomProcessStart?: number }).__axiomProcessStart;
  const report = buildReport();
  const origin = performance.timeOrigin;
  const payload = {
    ...report,
    process_to_page_origin_ms: startEpoch === undefined ? null : Math.round(origin - startEpoch),
    ...extra,
  };
  try {
    
    await invoke("perf_report", { report: payload });
  } catch {
    /* a failed report is simply absent; the run is not a result */
  }
}
