import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useEffect } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "../App";
import type { AnalysisPayload, InsightDoc, InsightReply } from "../bridge/types";
import { StudioProvider, useStudio } from "../state/studio";
import type { StudioApi } from "../state/studio";
import { DATASET, FakeBridge, ax01Status, err, ok, scriptedBridge } from "./fakeBridge";

afterEach(cleanup);

const holder: { api: StudioApi | null } = { api: null };
function Spy() {
  const value = useStudio();
  useEffect(() => {
    holder.api = value;
  });
  return null;
}
async function mount(bridge: FakeBridge) {
  render(
    <StudioProvider bridge={bridge}>
      <Spy />
      <App skipIntro />
    </StudioProvider>,
  );
  await waitFor(() => expect(holder.api!.state.engine).toBe("ready"));
}

/** TEST DOUBLE payloads: they exercise how the interface shows and sends, never what the engine computes. */
const analysis = (over: Partial<AnalysisPayload> = {}): AnalysisPayload =>
  ({
    analysis_id: "a1", created_utc: "2026-11-29T00:00:00+00:00", provenance: "executed", dataset_name: "data.csv", dataset_loaded: "d1", source: "manual",
    operation: "relate", result_sha256: "f".repeat(64), compute_seconds: 0.001, saved: true, save_error: null, passport: null, confirmation: null,
    core: { schema_version: "axiom.result/1", serializer: "s", policy_version: "p", operation: "relate", inputs: { raw_sha256: "a".repeat(64), dataset_sha256: "b".repeat(64), plan_sha256: "e".repeat(64), n_rows: 10, columns: [] }, plan: {}, warnings: [],
      result: { x: "x", y: "y", method: "pearson", n_rows_total: 10, n_used: 9, n_excluded: 1, excluded_missing_x_only: 1, excluded_missing_y_only: 0, excluded_missing_both: 0, coefficient: 0.5, undefined: null, minimum_n: 3 } },
    ...over,
  }) as unknown as AnalysisPayload;

const doc = (over: Partial<InsightDoc> = {}): InsightDoc => ({
  version: "axiom.insight/1", language: "en", operation: "relate", source: "deterministic", fallback: "not_requested",
  headline: "x and y: Pearson correlation 0.500",
  findings: [{ id: "e1", text: "Pearson correlation between x and y: 0.500 (based on 9 of 10 rows).", evidence: ["e1"], core: true }],
  hypotheses: [{ id: "h.confounding", text: "A third factor could produce this pattern.", economic: false, label: "hypothesis" }],
  limitations: [{ id: "l.relate_causal", text: "A correlation coefficient does not establish causation." }],
  next: [
    { id: "n.relate_other_method", text: "Run the other correlation method.", plan: { operation: "relate", x: "x", y: "y", method: "spearman" }, kind: "analysis" },
    { id: "x.design", text: "Testing a causal explanation is future research.", plan: null, kind: "future_research" },
  ],
  notices: ["Observations are computed by the Core.", "Deterministic summary", "Deterministic summary. AX-01 was not asked."],
  evidence: [{ id: "e1", kind: "relate.association", path: "result.coefficient", columns: ["x", "y"], values: { coefficient: 0.5 } }],
  context: [], truncated: [],
  identity: { result_sha256: "f".repeat(64), template_version: "axiom.insight.templates/1", catalogue_version: "axiom.insight.catalogue/1", insight_sha256: "9".repeat(64) },
  model: null, ...over,
});
const reply = (d: InsightDoc, status: InsightReply["status"] = "ok"): InsightReply => ({ status, insight: d, cached: false });

async function openResults(bridge: FakeBridge, a = analysis()) {
  bridge.on("list_datasets", () => ok({ active: "d1", datasets: [DATASET] }));
  bridge.on("open_saved", () => ok(a));
  bridge.on("plot_data", () => ok({ kind: "scatter", x: "x", y: "y", n_used: 1, n_shown: 1, sampled: false, sampling: "", points: [[1, 2]] }));
  await mount(bridge);
  await act(async () =>
    holder.api!.openRecent({ result_sha256: a.result_sha256, operation: "relate", dataset_name: "data.csv", n_rows: 10, created_utc: a.created_utc, source: "manual", plan: {} }),
  );
}

describe("Insights on the Results screen", () => {
  it("shows the deterministic summary without any model and separates observations from hypotheses", async () => {
    const bridge = scriptedBridge().on("insight_get", () => ok(reply(doc())));
    await openResults(bridge);
    const region = await screen.findByRole("region", { name: "Insights" });
    expect(await within(region).findByText(/0\.500 \(based on 9 of 10 rows\)/)).toBeInTheDocument();
    expect(within(region).getAllByText("Deterministic summary").length).toBeGreaterThan(0);
    expect(within(region).getByText("Computed")).toBeInTheDocument();
    expect(within(region).getByText("Hypothesis, not a finding")).toBeInTheDocument();
    expect(within(region).getByText(/does not establish causation/)).toBeInTheDocument();
    expect(bridge.count("insight_generate")).toBe(0); // opening a result never asks the model by itself
    expect(bridge.calls.find((c) => c.op === "insight_get")!.params).toEqual({ analysis_id: "a1", language: "en", context: [] });
  });

  it("offers the model only when it is ready, and an AX-01 answer is labelled as such", async () => {
    const bridge = scriptedBridge().on("insight_get", () => ok(reply(doc()))).on("insight_generate", () => ok(reply(doc({ source: "ax01", fallback: null, model: { pack_id: "p", pack_version: "1", adapter_sha256: "a", prompt: "axiom.insight.prompt/1", elapsed_ms: 5 } }))));
    await openResults(bridge);
    const button = await screen.findByRole("button", { name: /Refine with AX-01/ });
    expect(button).toBeDisabled(); // AX-01 not installed here
    cleanup();
    const ready = scriptedBridge().on("ax01_status", () => ok(ax01Status("ready"))).on("insight_get", () => ok(reply(doc()))).on("insight_generate", () => ok(reply(doc({ source: "ax01", fallback: null, model: { pack_id: "p", pack_version: "1", adapter_sha256: "a", prompt: "axiom.insight.prompt/1", elapsed_ms: 5 } }))));
    await openResults(ready);
    const enabled = await screen.findByRole("button", { name: /Refine with AX-01/ });
    await waitFor(() => expect(enabled).toBeEnabled());
    fireEvent.click(enabled);
    expect(await screen.findAllByText("AX-01-assisted interpretation")).not.toHaveLength(0);
    expect(ready.count("insight_generate")).toBe(1);
  });

  it("never asks the model automatically unless the setting is on", async () => {
    const bridge = scriptedBridge().on("ax01_status", () => ok(ax01Status("ready"))).on("insight_get", () => ok(reply(doc()))).on("insight_generate", () => ok(reply(doc())));
    await openResults(bridge);
    await screen.findByText(/0\.500 \(based on 9 of 10 rows\)/);
    await new Promise((r) => setTimeout(r, 30));
    expect(bridge.count("insight_generate")).toBe(0);
  });

  it("tells which validation rule rejected the model's selection, with the code, in the app language", async () => {
    const diagnostic = {
      version: "axiom.diagnostic/1", kind: "insight" as const, id: "insight.validation_failed.unknown_id", outcome: "validation_failed", code: "unknown_id",
      route: "model" as const, route_version: null, pack: { pack_id: "p", pack_version: "1" },
      message: { en: "DIAG-EN selection named an item that was not offered.", tr: "DIAG-TR sunulmayan öğe." },
    };
    const bridge = scriptedBridge()
      .on("ax01_status", () => ok(ax01Status("ready")))
      .on("insight_get", () => ok(reply(doc())))
      .on("insight_generate", () => ok({ ...reply(doc({ fallback: "validation_failed" }), "fallback"), error: "unknown_id", diagnostic }));
    await openResults(bridge);
    const ask = await screen.findByRole("button", { name: /Refine with AX-01/ });
    await waitFor(() => expect(ask).toBeEnabled());
    fireEvent.click(ask);
    expect(await screen.findByText(/DIAG-EN selection named an item that was not offered\. \(\d+\.\d s\)/)).toBeInTheDocument();
    expect(screen.getByText("insight.validation_failed.unknown_id")).toBeInTheDocument();
  });

  it("without a diagnostic the existing translated outcome line is used unchanged", async () => {
    const bridge = scriptedBridge()
      .on("ax01_status", () => ok(ax01Status("ready")))
      .on("insight_get", () => ok(reply(doc())))
      .on("insight_generate", () => ok(reply(doc({ fallback: "timeout" }), "fallback")));
    await openResults(bridge);
    const ask = await screen.findByRole("button", { name: /Refine with AX-01/ });
    await waitFor(() => expect(ask).toBeEnabled());
    fireEvent.click(ask);
    expect(await screen.findByText(/AX-01 did not answer in time, so the deterministic summary is shown/)).toBeInTheDocument();
  });

  it("shows an honest fallback notice and a cancel control while the model works", async () => {
    let release: (r: ReturnType<typeof ok>) => void = () => undefined;
    const bridge = scriptedBridge()
      .on("ax01_status", () => ok(ax01Status("ready")))
      .on("insight_get", () => ok(reply(doc())))
      .on("insight_generate", () => new Promise((resolve) => { release = resolve as typeof release; }))
      .on("insight_cancel", () => ok({ cancelled: true }));
    await openResults(bridge);
    const ask = await screen.findByRole("button", { name: /Refine with AX-01/ });
    await waitFor(() => expect(ask).toBeEnabled());
    fireEvent.click(ask);
    const cancel = await screen.findByRole("button", { name: "Cancel" });
    // the shared AX-01 status says what is running (here and in the status bar), not "Ready"
    expect(screen.getAllByText(/Working · selecting insights/).length).toBeGreaterThanOrEqual(2);
    fireEvent.click(cancel);
    expect(bridge.count("insight_cancel")).toBe(1);
    await act(async () => release(ok(reply(doc({ fallback: "cancelled", notices: ["Cancelled."] }), "cancelled"))));
    expect(await screen.findByText("Cancelled.")).toBeInTheDocument();
    // the outcome is told where the button was pressed, with a measured time, and the status returns to Ready
    expect(screen.getByText(/^Cancelled after \d+\.\d s\. The deterministic summary is shown\.$/)).toBeInTheDocument();
    expect(screen.queryByText(/Working · selecting insights/)).toBeNull();
    expect(screen.getAllByText("Deterministic summary").length).toBeGreaterThan(0);
  });

  it("ignores a late answer for a language the person has already left (stale response)", async () => {
    const releases: Record<string, () => void> = {};
    const bridge = scriptedBridge().on("insight_get", (p) => new Promise((resolve) => {
      releases[p.language as string] = () => resolve(ok(reply(doc({ language: p.language as "en" | "tr", headline: `headline-${p.language}` }))));
    }));
    await openResults(bridge);
    await waitFor(() => expect(releases.en).toBeDefined());
    fireEvent.click(within(await screen.findByRole("radiogroup", { name: "Language of this text" })).getByRole("radio", { name: "TR" }));
    await waitFor(() => expect(releases.tr).toBeDefined());
    await act(async () => { releases.tr?.(); });
    await act(async () => { releases.en?.(); }); // arrives last, but belongs to the previous request
    expect(await screen.findByText("headline-tr")).toBeInTheDocument();
    expect(screen.queryByText("headline-en")).toBeNull();
  });

  it("sends context only as the closed column and tag pairs the person chose", async () => {
    const bridge = scriptedBridge().on("insight_get", () => ok(reply(doc())));
    await openResults(bridge);
    await screen.findByText(/0\.500 \(based on 9 of 10 rows\)/);
    fireEvent.change(screen.getByRole("combobox", { name: "x" }), { target: { value: "education" } });
    await waitFor(() => expect(bridge.calls.filter((c) => c.op === "insight_get").pop()!.params.context).toEqual([{ column: "x", tag: "education" }]));
  });

  it("a suggested follow-up only fills the Analysis form; nothing runs", async () => {
    const bridge = scriptedBridge().on("insight_get", () => ok(reply(doc())));
    await openResults(bridge);
    fireEvent.click(await screen.findByRole("button", { name: "Open in Analysis" }));
    await waitFor(() => expect(holder.api!.state.screen).toBe("builder"));
    expect(bridge.count("confirm_run")).toBe(0);
    expect(bridge.count("propose_plan")).toBe(0);
    await waitFor(() => expect(holder.api!.state.prefill).toBeNull()); // consumed once
    expect(within(screen.getByRole("radiogroup", { name: "Method" })).getByRole("radio", { name: "Spearman" })).toHaveAttribute("aria-checked", "true"); // the suggested plan is in the form
    expect(holder.api!.state.review).toBeNull(); // and no preview exists until the person asks for one
  });

  it("future research has no run button, and a follow-up needs the dataset to be loaded", async () => {
    const bridge = scriptedBridge().on("insight_get", () => ok(reply(doc())));
    await openResults(bridge, analysis({ dataset_loaded: null }));
    const open = await screen.findByRole("button", { name: "Open in Analysis" });
    expect(open).toBeDisabled();
    expect(screen.getAllByRole("button", { name: "Open in Analysis" })).toHaveLength(1);
    expect(screen.getByText(/Future research, not available in this product/)).toBeInTheDocument();
  });

  it("shows the engine's error instead of inventing text, with a retry", async () => {
    let n = 0;
    const bridge = scriptedBridge().on("insight_get", () => (++n === 1 ? err("insight_unavailable") : ok(reply(doc()))));
    await openResults(bridge);
    expect(await screen.findByRole("alert")).toHaveTextContent(/insight_unavailable/);
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText(/0\.500 \(based on 9 of 10 rows\)/)).toBeInTheDocument();
  });

  it("can be turned off in Settings and then asks the service for nothing", async () => {
    const bridge = scriptedBridge().on("insight_get", () => ok(reply(doc())));
    await openResults(bridge);
    await screen.findByText(/0\.500 \(based on 9 of 10 rows\)/);
    await act(async () => holder.api!.setSettings({ insights_enabled: false }));
    expect(await screen.findByText("Insights are turned off in Settings.")).toBeInTheDocument();
    const before = bridge.count("insight_get");
    await new Promise((r) => setTimeout(r, 20));
    expect(bridge.count("insight_get")).toBe(before);
    expect(bridge.calls.find((c) => c.op === "set_settings")!.params).toEqual({ patch: { insights_enabled: false } });
  });

  it("renders Turkish through the same structure when the application language is Turkish", async () => {
    const bridge = scriptedBridge().on("insight_get", (p) => ok(reply(doc({ language: p.language as "en" | "tr", headline: p.language === "tr" ? "x ve y: Pearson korelasyonu 0,500" : "en" }))));
    await openResults(bridge);
    await act(async () => holder.api!.setSettings({ language: "tr" }));
    expect(await screen.findByText("x ve y: Pearson korelasyonu 0,500")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "İçgörüler" })).toBeInTheDocument();
    expect(screen.getByText("Hipotez, bulgu değil")).toBeInTheDocument();
    expect(bridge.calls.filter((c) => c.op === "insight_get").pop()!.params.language).toBe("tr");
  });
});
