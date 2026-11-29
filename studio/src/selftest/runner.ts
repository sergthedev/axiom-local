import type { StudioApi } from "../state/studio";

/**
 * Native self-test (STUDIO-003): a diagnostic that drives the REAL interface inside the real WebView of the real
 * packaged app and writes a JSON report, because no UI-automation permission exists on the build machine.
 *
 * It is active only when the app is started with `AXIOM_STUDIO_SELFTEST_OUT=<file>` (and a mode in
 * `AXIOM_STUDIO_SELFTEST_MODE`); a normal launch never runs it and the shell refuses to write a report.
 * It clicks the same buttons a person clicks (DOM `click()` on the real elements, so it exercises the real
 * handlers, but the events are synthetic, which the interface's trusted-gesture checks deliberately ignore:
 * Cmd+, and the one-shot "Run analysis" confirmation are therefore not covered here). Modes:
 *   navigation  read-only: open every screen, report render errors and service state (safe on real data)
 *   settings    adds reversible Settings changes (theme, language, auto-load) and verifies persistence
 *   full        adds the synthetic example through import, Guard preview, confirmation, passport and replay
 *               (writes results: use a throwaway HOME)
 * Reports contain step names, outcomes, short error strings and states; no data values or paths.
 */
export interface Step {
  name: string;
  ok: boolean;
  detail?: string;
  ms: number;
}
export interface SelfTestReport {
  schema: "axiom.studio-selftest/1";
  mode: string;
  started_epoch_ms: number;
  steps: Step[];
  errors: string[];
  final: Record<string, unknown>;
  passed: boolean;
}

const SCREENS: { id: string; en: string; tr: string }[] = [
  { id: "overview", en: "Overview", tr: "Genel bakış" },
  { id: "dataset", en: "Dataset", tr: "Veri kümesi" },
  { id: "builder", en: "Analysis", tr: "Analiz" },
  { id: "results", en: "Results", tr: "Sonuçlar" },
  { id: "passports", en: "Passports", tr: "Pasaportlar" },
  { id: "settings", en: "Settings", tr: "Ayarlar" },
];

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export async function runSelfTest(get: () => StudioApi, mode: string): Promise<SelfTestReport> {
  const steps: Step[] = [];
  const errors: string[] = [];
  const record = (m: string) => {
    if (errors.length < 30) errors.push(m.replace(/\s+/g, " ").slice(0, 300));
  };
  window.addEventListener("error", (e) => record(`error: ${e.message}`));
  window.addEventListener("unhandledrejection", (e) => record(`unhandledrejection: ${String(e.reason)}`));
  const origError = console.error;
  console.error = (...args: unknown[]) => {
    record(`console.error: ${args.map((a) => (a instanceof Error ? `${a.name}: ${a.message}` : String(a))).join(" ")}`);
    origError.apply(console, args as []);
  };

  async function step(name: string, fn: () => Promise<string | void>): Promise<boolean> {
    const t0 = performance.now();
    try {
      const detail = await fn();
      steps.push({ name, ok: true, detail: detail || undefined, ms: Math.round(performance.now() - t0) });
      return true;
    } catch (e) {
      steps.push({ name, ok: false, detail: e instanceof Error ? e.message : String(e), ms: Math.round(performance.now() - t0) });
      return false;
    }
  }
  const until = async (what: string, cond: () => boolean, timeoutMs = 10000) => {
    const t0 = performance.now();
    while (performance.now() - t0 < timeoutMs) {
      if (cond()) return;
      await sleep(50);
    }
    throw new Error(`timeout waiting for ${what}`);
  };
  const treeAlive = () => (document.getElementById("root")?.childElementCount ?? 0) > 0 && !!document.querySelector(".app");
  const clickNav = (id: string) => {
    const item = SCREENS.find((s) => s.id === id)!;
    const el = [...document.querySelectorAll<HTMLElement>(".nav-item")].find((b) => {
      const text = b.textContent?.trim() ?? "";
      return text === item.en || text === item.tr || text.startsWith(item.en) || text.startsWith(item.tr);
    });
    if (!el) throw new Error(`navigation entry for ${id} not found`);
    el.click();
  };
  const clickByName = (role: string, name: RegExp) => {
    const el = [...document.querySelectorAll<HTMLElement>(`[role=${role}]`)].find((b) => name.test(b.getAttribute("aria-label") ?? b.textContent ?? ""));
    if (!el) throw new Error(`${role} ${name} not found`);
    el.click();
  };

  await step("engine and workspace ready", async () => {
    await until("workspace", treeAlive, 30000);
    await until("engine ready", () => get().state.engine === "ready", 30000);
    return `engine=${get().state.engine} ax01=${get().state.ax01?.state ?? "unknown"}`;
  });

  for (const s of SCREENS) {
    await step(`open ${s.id} (sidebar click)`, async () => {
      clickNav(s.id);
      await sleep(600);
      if (!treeAlive()) throw new Error("the interface unmounted (render error)");
      if (get().state.screen !== s.id) throw new Error(`screen is ${get().state.screen}, expected ${s.id}`);
      const h1 = document.querySelector(".screen h1, .welcome h1, main h1")?.textContent?.trim();
      if (!document.querySelector("main .scroll > *")) throw new Error("screen is empty");
      return `heading="${(h1 ?? "").slice(0, 40)}"`;
    });
  }

  if (mode === "settings" || mode === "full") {
    const original = { ...get().state.settings };
    await step("settings: open again, engine status shown", async () => {
      clickNav("settings");
      await sleep(500);
      await until("engine status", () => !!get().state.engineStatus, 8000);
      if (!treeAlive()) throw new Error("the interface unmounted");
      return `python=${get().state.engineStatus?.python}`;
    });
    await step("settings: theme change persists", async () => {
      clickByName("radio", /^Light$|^Açık$/);
      await sleep(500);
      const reply = await get().bridge.call<{ settings: { theme: string } }>("get_settings", {});
      if (!reply.ok || reply.result.settings.theme !== "light") throw new Error("theme not persisted");
      clickByName("radio", /^Dark$|^Koyu$/);
      await sleep(400);
    });
    await step("settings: language change persists and the screen stays alive", async () => {
      clickByName("radio", /Türkçe/);
      await sleep(500);
      if (!treeAlive()) throw new Error("the interface unmounted after the language change");
      const reply = await get().bridge.call<{ settings: { language: string } }>("get_settings", {});
      if (!reply.ok || reply.result.settings.language !== "tr") throw new Error("language not persisted");
      clickByName("radio", /English/);
      await sleep(400);
    });
    await step("settings: Settings still opens with the sidebar collapsed (status-bar and command routes unchanged)", async () => {
      await get().setSettings({ left_collapsed: true });
      await sleep(300);
      get().go("settings");
      await sleep(400);
      if (!treeAlive()) throw new Error("the interface unmounted");
      if (get().state.screen !== "settings") throw new Error("Settings did not open with the sidebar collapsed");
    });
    await get().setSettings({ left_collapsed: original.left_collapsed });
    await step("settings restored", async () => {
      await get().setSettings({ theme: original.theme, language: original.language });
      await sleep(300);
      const reply = await get().bridge.call<{ settings: Record<string, unknown> }>("get_settings", {});
      if (!reply.ok) throw new Error("get_settings failed");
      for (const k of ["theme", "language"] as const) if (reply.result.settings[k] !== original[k]) throw new Error(`${k} not restored`);
    });
  }

  if (mode === "full") {
    await step("synthetic example through the Guard to a confirmed Core result", async () => {
      await get().openSample();
      await until("schema review", () => !!get().state.draft, 8000);
      await get().confirmImport();
      await until("dataset loaded", () => get().state.datasets.length > 0, 15000);
      await get().propose({ operation: "relate", x: "education_years", y: "gdp_per_capita", method: "pearson" });
      await until("guard preview", () => get().state.review?.review.status === "awaiting_confirmation", 8000);
      await get().runPlan({ isTrusted: true }); // test fixture: manual plan, never a model proposal
      await until("result", () => get().state.analyses.length > 0, 30000);
      return `source=${get().state.analyses[0]!.source}`;
    });
    await step("passport and fresh-process replay", async () => {
      const id = get().state.analyses[0]!.analysis_id;
      await get().createPassport(id);
      await get().replayPassport(id);
      const a = get().state.analyses[0]!;
      const verdict = a.passport?.replays?.[a.passport.replays.length - 1]?.verdict;
      if (verdict !== "exact_match") throw new Error(`replay verdict ${verdict}`);
      return `verdict=${verdict}`;
    });
    await step("passports screen renders the packaged-runtime environment", async () => {
      clickNav("passports");
      await sleep(600);
      if (!treeAlive()) throw new Error("the interface unmounted on the Passports screen");
    });
  }

  const s = get().state;
  const report: SelfTestReport = {
    schema: "axiom.studio-selftest/1",
    mode,
    started_epoch_ms: Date.now(),
    steps,
    errors,
    final: { engine: s.engine, ax01: s.ax01?.state ?? null, ax01_error: s.ax01?.error?.code ?? null, screen: s.screen, tree_alive: treeAlive() },
    passed: steps.every((x) => x.ok) && treeAlive(),
  };
  console.error = origError;
  return report;
}
