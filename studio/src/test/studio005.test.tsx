import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useEffect } from "react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { App } from "../App";
import type { AnalysisPayload } from "../bridge/types";
import { formatCell, isYearLike, orderGroups, preferAnalytic } from "../lib/display";
import { insertName } from "../components/ColumnChips";
import { StudioProvider, useStudio } from "../state/studio";
import type { StudioApi } from "../state/studio";
import { DATASET, FakeBridge, ax01Status, ok, scriptedBridge } from "./fakeBridge";

/**
 * STUDIO-005 regression tests. TEST DOUBLE payloads only: they check what the interface shows, sends and
 * refuses to send; no payload here is an analysis result and no model runs (the worker is never involved).
 */
afterEach(cleanup);
// a desktop-width window, so the Inspector is a side panel (below 1180 pt it becomes a drawer)
beforeEach(() => {
  Object.defineProperty(window, "innerWidth", { configurable: true, value: 1440 });
});
const inspector = () => document.querySelector("aside.inspector") as HTMLElement;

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

const MACRO = {
  ...DATASET,
  name: "macro.csv",
  n_columns: 3,
  columns: [
    { id: "c1", name: "year", display_name: "year", kind: "numeric", n_missing: 0, n_distinct: null },
    { id: "c2", name: "gdp_growth_pct", display_name: "gdp_growth_pct", kind: "numeric", n_missing: 0, n_distinct: null },
    { id: "c3", name: "cpi_inflation_pct", display_name: "cpi_inflation_pct", kind: "numeric", n_missing: 1, n_distinct: null },
  ],
};
const probe = (name = "next.csv") => ({
  name, file_size: 2048, encoding: "utf-8", bom: false, delimiter: ",", decimal: ".", needs_choice: [],
  header_error: null, n_columns: 2, sample_rows: [["a", "1"]], sample_records: 81, sample_truncated: false, notes: [],
  columns: [
    { index: 0, name: "province", proposed_kind: "text", n_sampled: 81, n_empty: 0, examples: ["a"], caution: null },
    { index: 1, name: "population", proposed_kind: "numeric", n_sampled: 81, n_empty: 0, examples: ["1"], caution: null },
  ],
  supported: { encodings: [], delimiters: [], decimals: [], decimal_comma_requires: ";" },
});

async function openMacro(bridge: FakeBridge) {
  bridge.on("list_datasets", () => ok({ active: "d1", datasets: [MACRO] }));
  bridge.on("preview_rows", () => ok({ offset: 0, n_rows: 2, rows: [[1990, 9.27, 60.3], [1991, 0.72, null]], first_ordinal: 1 }));
  await mount(bridge);
  await waitFor(() => expect(holder.api!.state.activeId).toBe("d1"));
}

describe("display helpers (no statistic is computed here)", () => {
  it("recognises year columns by name only, in English and Turkish", () => {
    for (const n of ["year", "Year", "fiscal_year", "yıl", "YIL", "yil", "survey-year"]) expect(isYearLike(n), n).toBe(true);
    for (const n of ["years_of_schooling", "gdp_per_capita_usd_2015", "yearly_income", "x", "population_2024"]) expect(isYearLike(n), n).toBe(false);
  });
  it("writes years without a thousands separator and leaves other numbers alone", () => {
    expect(formatCell(1990, "year", "en")).toBe("1990");
    expect(formatCell(2024, "yıl", "tr")).toBe("2024");
    expect(formatCell(5188.182444, "gdp_per_capita_usd_2015", "en")).toBe("5,188.182444");
    expect(formatCell(1990, "population", "en")).toBe("1,990");
  });
  it("offers measures before a year column, and keeps every column available", () => {
    const cols = MACRO.columns;
    expect(preferAnalytic(cols).map((c) => c.name)).toEqual(["gdp_growth_pct", "cpi_inflation_pct", "year"]);
    expect(preferAnalytic([cols[0]!, cols[1]!]).map((c) => c.name)).toEqual(["year", "gdp_growth_pct"]);
  });
  it("orders groups by the language's alphabet or by a statistic, as a copy", () => {
    const g = (key: string, mean: number | null, median: number | null, n: number) => ({ key, n_valid: n, stats: { mean, median } });
    const groups = [g("Kuzeydoğu Anadolu", 8800, 8700, 7), g("İstanbul", 22600, 22600, 1), g("Ege", 12225, 11800, 8), g("Akdeniz", null, null, 0)];
    const frozen = JSON.stringify(groups);
    expect(orderGroups(groups, "name", "tr").map((x) => x.key)).toEqual(["Akdeniz", "Ege", "İstanbul", "Kuzeydoğu Anadolu"]);
    expect(orderGroups(groups, "mean", "tr").map((x) => x.key)).toEqual(["İstanbul", "Ege", "Kuzeydoğu Anadolu", "Akdeniz"]);
    expect(orderGroups(groups, "size", "en").map((x) => x.key)).toEqual(["Ege", "Kuzeydoğu Anadolu", "İstanbul", "Akdeniz"]);
    expect(JSON.stringify(groups)).toBe(frozen); // never reordered in place
  });
  it("inserts a column name with exactly one space", () => {
    expect(insertName("", "x")).toBe("x");
    expect(insertName("relate", "x")).toBe("relate x");
    expect(insertName("relate ", "x")).toBe("relate x");
  });
});

describe("Explorer and Inspector", () => {
  it("shows years as 1990 in the data table", async () => {
    const bridge = scriptedBridge();
    await openMacro(bridge);
    act(() => holder.api!.go("dataset"));
    const table = await screen.findByRole("table");
    expect(await within(table).findByText("1990")).toBeInTheDocument();
    expect(within(table).queryByText("1,990")).toBeNull();
  });

  it("profiles a selected numeric column with the service histogram, labelled as a display aid", async () => {
    const bridge = scriptedBridge().on("histogram", (p) => ok({ column: p.column, n_valid: 34, n_missing: 0, min: -5.25, max: 11, constant: false, unavailable: null, edges: [-5.25, 0, 5, 11], counts: [4, 10, 20], kind: "display_histogram" }));
    await openMacro(bridge);
    act(() => holder.api!.go("dataset"));
    fireEvent.click(await screen.findByRole("button", { name: /gdp_growth_pct/ }));
    expect(await screen.findByText(/Display aid from the Studio service/)).toBeInTheDocument();
    expect(bridge.calls.find((c) => c.op === "histogram")!.params).toEqual({ dataset_id: "d1", column: "gdp_growth_pct", bins: 20 });
    const insp = inspector();
    expect(within(insp).getByText("34 / 10")).toBeInTheDocument();
    expect(within(insp).getByText("\u22125.25 – 11")).toBeInTheDocument(); // the actual extrema, typographic minus
    expect(bridge.count("confirm_run")).toBe(0);
  });

  it("describes the file under review in the Inspector, not the dataset that was open before", async () => {
    const bridge = scriptedBridge().on("probe_csv", () => ok(probe("provinces.csv")));
    await openMacro(bridge);
    act(() => holder.api!.go("dataset"));
    await act(async () => holder.api!.importGrant({ file_id: "g2", name: "provinces.csv" }));
    const insp = inspector();
    expect(within(insp).getByText("File under review")).toBeInTheDocument();
    expect(within(insp).getByText("provinces.csv")).toBeInTheDocument();
    expect(within(insp).getByText("Ready to confirm")).toBeInTheDocument();
    expect(within(insp).queryByText("macro.csv")).toBeNull();
  });
});

describe("Analysis requests", () => {
  it("offers measures first, real column chips and a data-aware example; chips only edit the text", async () => {
    const bridge = scriptedBridge();
    await openMacro(bridge);
    act(() => holder.api!.go("builder"));
    // Relate defaults skip the year column
    await waitFor(() => expect(screen.getAllByRole("combobox")[0]).toHaveValue("gdp_growth_pct"));
    fireEvent.click(screen.getByRole("radio", { name: "Rules" }));
    const box = await screen.findByRole("textbox");
    expect(box).toHaveAttribute("placeholder", "For example: how is gdp_growth_pct related to cpi_inflation_pct?");
    fireEvent.change(box, { target: { value: "correlation between" } });
    fireEvent.click(screen.getByRole("button", { name: "Insert cpi_inflation_pct into the request" }));
    fireEvent.click(screen.getByRole("button", { name: "Insert gdp_growth_pct into the request" }));
    expect(box).toHaveValue("correlation between cpi_inflation_pct gdp_growth_pct");
    expect(bridge.count("propose_rules")).toBe(0);
  });

  it("explains a CLARIFY reason in plain words and keeps the code visible", async () => {
    const bridge = scriptedBridge().on("propose_rules", () => ok({ status: "clarify", code: null, reason: "missing_column", details: {}, confirmation: null, router_input: { request: "r", schema: { columns: [] } } }));
    await openMacro(bridge);
    act(() => holder.api!.go("builder"));
    fireEvent.click(await screen.findByRole("radio", { name: "Rules" }));
    fireEvent.change(await screen.findByRole("textbox"), { target: { value: "is inflation related to growth" } });
    fireEvent.click(screen.getByRole("button", { name: "Propose a plan" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/Name the columns to use exactly as they appear in the dataset/);
    expect(screen.getByText("missing_column")).toBeInTheDocument();
    expect(screen.getByText("Reason code")).toBeInTheDocument();
  });

  it("shows one honest AX-01 status while a plan request runs: Working, elapsed time, announced once", async () => {
    let release: (v: unknown) => void = () => undefined;
    const bridge = scriptedBridge()
      .on("ax01_status", () => ok(ax01Status("ready")))
      .on("ax01_propose", () => new Promise((resolve) => { release = resolve as (v: unknown) => void; }));
    await openMacro(bridge);
    act(() => holder.api!.go("builder"));
    fireEvent.click(await screen.findByRole("radio", { name: "AX-01" }));
    fireEvent.change(await screen.findByRole("textbox"), { target: { value: "relate growth and inflation" } });
    fireEvent.click(screen.getByRole("button", { name: /Ask AX-01/ }));
    await waitFor(() => expect(screen.getAllByText(/Working · proposing a plan/).length).toBeGreaterThanOrEqual(2));
    // a single polite live region carries the state; the ticking time is hidden from it
    const live = document.querySelectorAll('.ax01-status [aria-live="polite"]');
    expect(live).toHaveLength(1);
    expect(live[0]!.textContent).toBe("Working · proposing a plan");
    expect(document.querySelector(".ax01-status .ax01-elapsed")?.getAttribute("aria-hidden")).toBe("true");
    // a reduced-motion alternative exists next to the spinner
    expect(document.querySelector(".ax01-status .static-dot")).not.toBeNull();
    await act(async () => release(ok({ status: "cancelled", code: null, reason: null, details: {}, confirmation: null })));
    await waitFor(() => expect(screen.queryByText(/Working · proposing a plan/)).toBeNull());
    expect(bridge.count("confirm_run")).toBe(0);
  });
});

const compareAnalysis = (): AnalysisPayload =>
  ({
    analysis_id: "a2", created_utc: "2026-11-29T00:00:00+00:00", provenance: "executed", dataset_name: "provinces.csv", dataset_loaded: "d1", source: "manual",
    operation: "compare", result_sha256: "f".repeat(64), compute_seconds: 0.002, saved: true, save_error: null, passport: null, confirmation: null,
    core: {
      schema_version: "axiom.result/1", serializer: "s", policy_version: "p", operation: "compare",
      inputs: { raw_sha256: "a".repeat(64), dataset_sha256: "b".repeat(64), plan_sha256: "e".repeat(64), n_rows: 16, columns: [] }, plan: {}, warnings: [],
      result: {
        measure: "gdp", group_by: "region", n_groups: 3, n_rows_total: 16, n_missing_group_key: 0,
        groups: [
          { key: "Ege", n_valid: 8, n_missing: 0, stats: { min: 1, q1: 2, median: 3, mean: 3, q3: 4, max: 5, iqr: 2, sample_sd: 1, sample_variance: 1 }, undefined: {} },
          { key: "Kuzeydoğu", n_valid: 7, n_missing: 0, stats: { min: 1, q1: 1, median: 2, mean: 2, q3: 2, max: 3, iqr: 1, sample_sd: 1, sample_variance: 1 }, undefined: {} },
          { key: "İstanbul", n_valid: 1, n_missing: 0, stats: { min: 9, q1: 9, median: 9, mean: 9, q3: 9, max: 9, iqr: 0, sample_sd: null, sample_variance: null }, undefined: {} },
        ],
      },
    },
  }) as unknown as AnalysisPayload;

describe("Results", () => {
  async function openCompare(bridge: FakeBridge, language: "en" | "tr" = "en") {
    const a = compareAnalysis();
    bridge.on("list_datasets", () => ok({ active: "d1", datasets: [DATASET] }));
    bridge.on("open_saved", () => ok(a));
    await mount(bridge);
    if (language === "tr") await act(async () => holder.api!.setSettings({ language: "tr" }));
    await act(async () => holder.api!.openRecent({ result_sha256: a.result_sha256, operation: "compare", dataset_name: "provinces.csv", n_rows: 16, created_utc: a.created_utc, source: "manual", plan: {} }));
    return a;
  }
  const rowKeys = () => within(screen.getAllByRole("table").at(-1)!).getAllByRole("row").slice(1).map((r) => r.querySelector("td")!.textContent);

  it("orders groups for display only: Turkish alphabet, then by mean, without another service call", async () => {
    const bridge = scriptedBridge();
    const a = await openCompare(bridge, "tr");
    const before = JSON.stringify(a.core);
    expect(await screen.findByText("3 grup")).toBeInTheDocument();
    expect(rowKeys()).toEqual(["Ege", "İstanbul", "Kuzeydoğu"]);
    const calls = bridge.calls.length;
    fireEvent.click(within(screen.getByRole("radiogroup", { name: "Sıra" })).getByRole("radio", { name: "Ortalama" }));
    expect(rowKeys()).toEqual(["İstanbul", "Ege", "Kuzeydoğu"]);
    expect(bridge.calls.slice(calls).filter((c) => c.op !== "ax01_status")).toEqual([]);
    expect(JSON.stringify(a.core)).toBe(before);
    expect(screen.getByText(/Yalnızca görüntüleme sırası/)).toBeInTheDocument();
  });

  it("writes the provenance on its own line, without a leading separator", async () => {
    const bridge = scriptedBridge();
    await openCompare(bridge);
    const ctx = document.querySelector(".results-head .context")!;
    expect(ctx.children[1]!.textContent).toBe("Computed by the deterministic engine · Computed in 0.002 s");
    expect(ctx.textContent!.startsWith("·")).toBe(false);
  });
});

describe("Overview and status bar", () => {
  it("welcomes a returning person back and resumes the latest result in one click", async () => {
    const item = { result_sha256: "f".repeat(64), operation: "compare", dataset_name: "provinces.csv", n_rows: 16, created_utc: "2026-11-29T00:00:00+00:00", source: "manual", plan: {} };
    const bridge = scriptedBridge()
      .on("list_recent", () => ok({ persistent: true, items: [item] }))
      .on("open_saved", () => ok(compareAnalysis()));
    await mount(bridge);
    expect(await screen.findByRole("heading", { name: "Welcome back." })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Continue: Compare · provinces.csv" }));
    await waitFor(() => expect(holder.api!.state.screen).toBe("results"));
    expect(bridge.calls.find((c) => c.op === "open_saved")!.params).toEqual({ result_sha256: "f".repeat(64) });
    expect(bridge.count("confirm_run")).toBe(0);
  });

  it("keeps the first-run welcome without history", async () => {
    await mount(scriptedBridge());
    expect(await screen.findByRole("heading", { name: "Explore your data." })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Continue/ })).toBeNull();
  });

  it("shows the app version from the bundle's build record, with the Core version on hover", async () => {
    const bridge = scriptedBridge();
    bridge.buildInfo = async () => ({ available: true, app_version: "0.3.0" });
    await mount(bridge);
    const v = await screen.findByText("AXIOM Studio 0.3.0");
    expect(v).toHaveAttribute("title", "Core axiom 0.0.0");
  });
});
