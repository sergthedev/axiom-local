import { invoke } from "@tauri-apps/api/core";
import type { SelfTestReport } from "./runner";

/** Asks the shell whether a self-test run was requested (environment variable set by the person). */
export async function selfTestConfig(): Promise<{ enabled: boolean; mode: string }> {
  if (typeof window === "undefined" || !("__TAURI_INTERNALS__" in window)) return { enabled: false, mode: "" };
  try {
    return await invoke<{ enabled: boolean; mode: string }>("selftest_config");
  } catch {
    return { enabled: false, mode: "" };
  }
}

export async function selfTestReport(report: SelfTestReport): Promise<void> {
  try {
    await invoke("selftest_report", { report });
  } catch {
    /* an unwritten report is simply absent */
  }
}
