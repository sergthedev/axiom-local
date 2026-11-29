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
 *   persist-off  turns the automatic AX-01 load off and leaves it off (isolated store only)
 *   persist-check  expects it off from the previous launch (no automatic load), then turns it back on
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

const SCREENS = ["overview", "dataset", "builder", "results", "passports", "settings"].map((id) => ({ id }));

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
    const el = document.querySelector<HTMLElement>(`.nav-item[data-screen-target="${id}"]`);
    if (!el) throw new Error(`navigation entry for ${id} not found`);
    el.click();
  };
  /** Click one option of one radio group (groups are found by their label: words like "Açık" occur in two groups). */
  const clickInGroup = (group: RegExp, option: RegExp) => {
    const g = [...document.querySelectorAll<HTMLElement>("[role=radiogroup]")].find((x) => group.test(x.getAttribute("aria-label") ?? ""));
    if (!g) throw new Error(`radio group ${group} not found`);
    const el = [...g.querySelectorAll<HTMLElement>("[role=radio]")].find((b) => option.test(b.textContent?.trim() ?? ""));
    if (!el) throw new Error(`option ${option} not found in group ${group}`);
    el.click();
  };
  const THEME = /Theme|Tema/i;
  const LANGUAGE = /Language|Dil/i;
  const AUTOLOAD = /AX-01/;

  await step("engine and workspace ready", async () => {
    await until("workspace", treeAlive, 30000);
    await until("engine ready", () => get().state.engine === "ready", 30000);
    return `engine=${get().state.engine} ax01=${get().state.ax01?.state ?? "unknown"}`;
  });

  const autoloadAtStart = get().state.settings.ax01_autoload;
  // The automatic AX-01 load (if enabled and a pack is installed) runs concurrently with everything below; record how it ends.
  const modelStart = performance.now();
  const modelStates: [string, number][] = [];
  const watcher = window.setInterval(() => {
    const st = get().state.ax01?.state;
    if (st && modelStates[modelStates.length - 1]?.[0] !== st) modelStates.push([st, Math.round(performance.now() - modelStart)]);
  }, 100);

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

  if (mode === "persist-off") {
    await step("settings: automatic AX-01 load switched off", async () => {
      clickNav("settings");
      await sleep(500);
      clickInGroup(AUTOLOAD, /^Off$|^Kapalı$/);
      await sleep(500);
      const reply = await get().bridge.call<{ settings: { ax01_autoload: boolean } }>("get_settings", {});
      if (!reply.ok || reply.result.settings.ax01_autoload !== false) throw new Error("not persisted");
    });
  }
  if (mode === "persist-check") {
    await step("settings: automatic load is off after reopening, and no automatic load happened", async () => {
      if (get().state.settings.ax01_autoload !== false) throw new Error("the setting was not restored from disk");
      await sleep(25000); // long enough for verification and loading to have started if it were going to
      const st = get().state.ax01?.state;
      if (st !== "installed") throw new Error(`model state is ${st}, expected installed (no automatic load)`);
      return "state stayed installed for 25 s after the intro";
    });
    await step("settings: automatic load switched back on", async () => {
      clickNav("settings");
      await sleep(500);
      clickInGroup(AUTOLOAD, /^On$|^Açık$/);
      await sleep(500);
      const reply = await get().bridge.call<{ settings: { ax01_autoload: boolean } }>("get_settings", {});
      if (!reply.ok || reply.result.settings.ax01_autoload !== true) throw new Error("not persisted");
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
      clickInGroup(THEME, /^Light$|^Açık$/);
      await sleep(500);
      const reply = await get().bridge.call<{ settings: { theme: string } }>("get_settings", {});
      if (!reply.ok || reply.result.settings.theme !== "light") throw new Error("theme not persisted");
      clickInGroup(THEME, /^Dark$|^Koyu$/);
      await sleep(400);
    });
    await step("settings: language change persists and the screen stays alive", async () => {
      clickInGroup(LANGUAGE, /Türkçe/);
      await sleep(500);
      if (!treeAlive()) throw new Error("the interface unmounted after the language change");
      const reply = await get().bridge.call<{ settings: { language: string } }>("get_settings", {});
      if (!reply.ok || reply.result.settings.language !== "tr") throw new Error("language not persisted");
      clickInGroup(LANGUAGE, /English/);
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
      const verdictOf = () => {
        const a = get().state.analyses.find((x) => x.analysis_id === id);
        return a?.passport?.replays?.[a.passport.replays.length - 1]?.verdict;
      };
      await until("replay verdict", () => verdictOf() !== undefined, 60000);
      if (verdictOf() !== "exact_match") throw new Error(`replay verdict ${verdictOf()}`);
      return `verdict=${verdictOf()}`;
    });
    await step("insights: deterministic bilingual summary on Results (no model asked)", async () => {
      clickNav("results");
      const panel = () => document.querySelector<HTMLElement>(".insights");
      await until("insights panel", () => !!panel()?.querySelector(".insights-headline"), 15000);
      const en = panel()!.querySelector(".insights-headline")!.textContent ?? "";
      const before = get().state.ax01?.requests_made ?? 0;
      if (!/correlation/i.test(en)) throw new Error(`unexpected English headline: ${en}`);
      if (!panel()!.querySelector(".insight-tag.hyp") || !panel()!.querySelector(".insight-tag.obs")) throw new Error("observations and hypotheses are not both labelled");
      await get().setSettings({ language: "tr" });
      await until("Turkish insight", () => /korelasyon/i.test(panel()?.querySelector(".insights-headline")?.textContent ?? ""), 15000);
      await get().setSettings({ language: "en" });
      await until("English insight again", () => /correlation/i.test(panel()?.querySelector(".insights-headline")?.textContent ?? ""), 15000);
      if ((get().state.ax01?.requests_made ?? 0) !== before) throw new Error("the self-test must not ask the model");
      return `headline="${en.slice(0, 60)}" model_requests_unchanged=${before}`;
    });
    await step("passports screen renders the packaged-runtime environment", async () => {
      clickNav("passports");
      await sleep(600);
      if (!treeAlive()) throw new Error("the interface unmounted on the Passports screen");
    });
  }

  await step("AX-01 settles (automatic load result)", async () => {
    const st0 = get().state.ax01?.state;
    if (!autoloadAtStart || !st0 || ["not_installed", "unsupported"].includes(st0)) return `no automatic load expected (state ${st0})`;
    await until("model ready or error", () => ["ready", "error"].includes(get().state.ax01?.state ?? ""), 180000);
    const ax = get().state.ax01!;
    if (ax.state !== "ready") throw new Error(`model ended in ${ax.state}: ${ax.error?.code}`);
    if (!ax.verification) throw new Error("ready without verification evidence");
    return `ready after ${Math.round(performance.now() - modelStart)} ms from the start of the self-test`;
  });
  window.clearInterval(watcher);

  const s = get().state;
  const report: SelfTestReport = {
    schema: "axiom.studio-selftest/1",
    mode,
    started_epoch_ms: Date.now(),
    steps,
    errors,
    final: {
      engine: s.engine,
      ax01: s.ax01?.state ?? null,
      ax01_error: s.ax01?.error?.code ?? null,
      ax01_transitions_ms: modelStates,
      ax01_status: s.ax01 ? { verification: s.ax01.verification, last_load: s.ax01.last_load, limits: s.ax01.limits, requests_made: s.ax01.requests_made } : null,
      screen: s.screen,
      tree_alive: treeAlive(),
    },
    passed: steps.every((x) => x.ok) && treeAlive(),
  };
  console.error = origError;
  return report;
}
