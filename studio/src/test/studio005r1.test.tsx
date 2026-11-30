import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useEffect } from "react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { App } from "../App";
import type { AnalysisPayload, ClusterMembers, EligibilityPreview, Histogram, PlotDomain } from "../bridge/types";
import { logTicks } from "../components/charts";
import { classifyWarning } from "../lib/warnings";
import { StudioProvider, useStudio } from "../state/studio";
import type { StudioApi } from "../state/studio";
import { DATASET, FakeBridge, VIEW, ax01Status, err, ok, scriptedBridge } from "./fakeBridge";

/**
 * STUDIO-005 R1 interface tests. TEST DOUBLE payloads only: they check what the interface shows, sends and refuses to
 * send. No payload here is an analysis result, and no model runs (the worker is never involved).
 */
afterEach(cleanup);
beforeEach(() => {
  Object.defineProperty(window, "innerWidth", { configurable: true, value: 1440 });
});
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
const inspector = () => document.querySelector("aside.inspector") as HTMLElement;

const DS = {
  ...DATASET,
  name: "macro.csv",
  n_rows: 35,
  n_columns: 3,
  columns: [
    { id: "c1", name: "year", display_name: "year", kind: "numeric", n_missing: 0, n_distinct: null },
    { id: "c2", name: "growth", display_name: "growth", kind: "numeric", n_missing: 0, n_distinct: null },
    { id: "c3", name: "const", display_name: "const", kind: "numeric", n_missing: 1, n_distinct: null },
  ],
};
const hist = (over: Partial<Histogram> = {}): Histogram => ({
  column: "const", n_valid: 34, n_missing: 1, min: 100, max: 100, constant: true, unavailable: null, edges: [], counts: [], kind: "display_histogram", ...over,
});

async function openDataset(bridge: FakeBridge) {
  bridge.on("list_datasets", () => ok({ active: "d1", datasets: [DS] }));
  bridge.on("preview_rows", () => ok({ offset: 0, n_rows: 2, rows: [[1990, 9.27, 60.3]], first_ordinal: 1 }));
  await mount(bridge);
  await waitFor(() => expect(holder.api!.state.activeId).toBe("d1"));
  act(() => holder.api!.go("dataset"));
}

/* ----------------------------------------------------------------------------------- A: histogram */

describe("Column profile (histogram correctness)", () => {
  it("shows the actual range of a constant column, not a widened bin range, and draws no bars", async () => {
    const bridge = scriptedBridge().on("histogram", () => ok(hist()));
    await openDataset(bridge);
    fireEvent.click(await screen.findByRole("button", { name: /const/ }));
    expect(await within(inspector()).findByText(/Every valid value is 100 \(34 values\)/)).toBeInTheDocument();
    expect(within(inspector()).getByText("100 – 100")).toBeInTheDocument();
    expect(within(inspector()).queryByText(/99\.5/)).toBeNull();
    expect(inspector().querySelector("svg.chart")).toBeNull();
  });

  it("labels bin edges honestly when an older service sends no extrema", async () => {
    const legacy = { column: "const", n_valid: 34, edges: [99.5, 100.5], counts: [34], kind: "display_histogram" };
    const bridge = scriptedBridge().on("histogram", () => ok(legacy));
    await openDataset(bridge);
    fireEvent.click(await screen.findByRole("button", { name: /const/ }));
    expect(await within(inspector()).findByText("Bin extent")).toBeInTheDocument();
    expect(within(inspector()).queryByText("Range")).toBeNull();
  });

  it("says why the bars are missing when the range cannot be binned, and still shows the extrema", async () => {
    const bridge = scriptedBridge().on("histogram", () => ok(hist({ constant: false, min: -1.7e308, max: 1.7e308, unavailable: "range_overflow" })));
    await openDataset(bridge);
    fireEvent.click(await screen.findByRole("button", { name: /const/ }));
    expect(await within(inspector()).findByText(/too wide to divide into bins/)).toBeInTheDocument();
    expect(within(inspector()).getByText("Range")).toBeInTheDocument();
  });

  it("shows an actionable message when the bridge rejects or the service fails, never an empty profile", async () => {
    const rejecting = scriptedBridge().on("histogram", () => Promise.reject(new Error("bridge down")));
    await openDataset(rejecting);
    fireEvent.click(await screen.findByRole("button", { name: /const/ }));
    expect(await within(inspector()).findByText(/The profile could not be computed/)).toBeInTheDocument();
    cleanup();
    const failing = scriptedBridge().on("histogram", () => err("invalid_params"));
    await openDataset(failing);
    fireEvent.click(await screen.findByRole("button", { name: /const/ }));
    expect(await within(inspector()).findByText(/The profile could not be computed/)).toBeInTheDocument();
  });

  it("ignores a late answer for a column that is no longer selected", async () => {
    let releaseFirst!: () => void;
    const first = new Promise<void>((resolve) => (releaseFirst = resolve));
    const bridge = scriptedBridge().on("histogram", async (p) => {
      if (p.column === "const") {
        await first;
        return ok(hist({ column: "const" }));
      }
      return ok(hist({ column: "growth", constant: false, min: 1, max: 9, n_valid: 35, edges: [1, 5, 9], counts: [20, 15] }));
    });
    await openDataset(bridge);
    fireEvent.click(await screen.findByRole("button", { name: /const/ }));
    fireEvent.click(await screen.findByRole("button", { name: /growth/ }));
    expect(await within(inspector()).findByText("1 – 9")).toBeInTheDocument();
    await act(async () => releaseFirst());
    expect(within(inspector()).queryByText("100 – 100")).toBeNull(); // the late constant-column answer is dropped
    expect(within(inspector()).getByText("1 – 9")).toBeInTheDocument();
  });
});

/* ------------------------------------------------------------------------------------ typed minus */

describe("Typographic minus", () => {
  it("shows a negative column range with U+2212 while the bridge payload stays numeric", async () => {
    const bridge = scriptedBridge().on("histogram", () => ok(hist({ constant: false, min: -8, max: 0, edges: [-8, 0], counts: [34] })));
    await openDataset(bridge);
    fireEvent.click(await screen.findByRole("button", { name: /growth/ }));
    expect(await within(inspector()).findByText("−8 – 0")).toBeInTheDocument();
  });
});

/* ------------------------------------------------------------------------- C: eligibility preview */

const ELIG: EligibilityPreview = {
  operation: "relate", unit: "rows", exact: true, n_total: 35, n_used: 34, n_excluded: 1,
  reasons: [{ code: "missing_x_only", column: "x", n: 1 }, { code: "missing_y_only", column: "y", n: 0 }, { code: "missing_both", column: null, n: 0 }],
  rule: "paired complete cases", plan_sha256: "e".repeat(64), dataset_sha256: "b".repeat(64),
};

async function openPreview(bridge: FakeBridge) {
  bridge.on("list_datasets", () => ok({ active: "d1", datasets: [DATASET] }));
  bridge.on("propose_plan", () => ok({ status: "awaiting_confirmation", code: null, reason: null, details: {}, confirmation: VIEW }));
  await mount(bridge);
  await waitFor(() => expect(holder.api!.state.activeId).toBe("d1"));
  act(() => holder.api!.go("builder"));
  await act(async () => holder.api!.propose({ operation: "relate", x: "x", y: "y", method: "pearson" }));
}

describe("Missing-data preview inside the Guard preview", () => {
  it("asks only with the server's own token and digest, shows exact counts, and runs nothing", async () => {
    const bridge = scriptedBridge().on("preview_eligibility", () => ok(ELIG));
    await openPreview(bridge);
    expect(await screen.findByTestId("eligibility-counts")).toHaveTextContent("34 of 35 rows used · 1 left out");
    expect(screen.getByText("Missing only in x")).toBeInTheDocument();
    expect(screen.queryByText("Missing only in y")).toBeNull(); // zero reasons are not listed
    expect(bridge.calls.find((c) => c.op === "preview_eligibility")!.params).toEqual({ dataset_id: "d1", token: VIEW.token, digest: VIEW.confirmation_digest });
    expect(bridge.count("confirm_run")).toBe(0);
    expect(bridge.count("create_passport")).toBe(0);
  });

  it("keeps the preview and its Run button usable when the counts are unavailable", async () => {
    const bridge = scriptedBridge().on("preview_eligibility", () => err("preview_not_current"));
    await openPreview(bridge);
    expect(await screen.findByText(/counts are not available right now/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Run analysis/ })).toBeEnabled();
    bridge.handlers.set("preview_eligibility", () => Promise.reject(new Error("down")));
  });

  it("says when no rows are left out and when the Core will refuse a cluster for too few rows", async () => {
    const none: EligibilityPreview = { ...ELIG, n_used: 35, n_excluded: 0, reasons: [] };
    const bridge = scriptedBridge().on("preview_eligibility", () => ok(none));
    await openPreview(bridge);
    expect(await screen.findByTestId("eligibility-counts")).toHaveTextContent("35 of 35 rows used · none left out");
    cleanup();
    const few: EligibilityPreview = { operation: "cluster", unit: "rows", exact: true, n_total: 12, n_used: 1, n_excluded: 11, k: 3, enough_rows: false, per_column: [{ column: "a", n_missing: 4 }], reasons: [{ code: "missing_any_feature", column: null, n: 11 }], rule: "complete cases", plan_sha256: "e".repeat(64), dataset_sha256: "b".repeat(64) };
    const b2 = scriptedBridge().on("preview_eligibility", () => ok(few));
    await openPreview(b2);
    expect(await screen.findByText(/Only 1 eligible rows for k = 3: the Core will refuse this plan/)).toBeInTheDocument();
  });

  it("describes compare and inspect counts with their own units", async () => {
    const compare: EligibilityPreview = { operation: "compare", unit: "rows", exact: true, n_total: 81, n_used: 79, n_excluded: 2, n_groups: 12, n_measure_missing: 3, n_measure_valid: 76, reasons: [{ code: "missing_group_key", column: "region", n: 2 }], rule: "x", plan_sha256: "e".repeat(64), dataset_sha256: "b".repeat(64) };
    await openPreview(scriptedBridge().on("preview_eligibility", () => ok(compare)));
    expect(await screen.findByText(/12 groups · 76 valid and 3 missing measure values \(cells\)/)).toBeInTheDocument();
    cleanup();
    const inspect: EligibilityPreview = { operation: "inspect", unit: "cells", exact: true, n_total: 35, columns: [{ column: "unemp", n_valid: 34, n_missing: 1 }], reasons: [], rule: "x", plan_sha256: "e".repeat(64), dataset_sha256: "b".repeat(64) };
    await openPreview(scriptedBridge().on("preview_eligibility", () => ok(inspect)));
    expect(await screen.findByText("34 valid · 1 missing")).toBeInTheDocument();
    expect(screen.queryByTestId("eligibility-counts")).toBeNull(); // no invented "rows used" for Inspect
  });
});

/* --------------------------------------------------------------------- B: cluster membership, D: link */

const clusterAnalysis = (over: Partial<AnalysisPayload> = {}): AnalysisPayload =>
  ({
    analysis_id: "k1", created_utc: "2026-11-29T00:00:00+00:00", provenance: "saved_file", dataset_name: "provinces.csv", dataset_loaded: null, source: "manual",
    operation: "cluster", result_sha256: "f".repeat(64), compute_seconds: null, saved: true, save_error: null, passport: null, confirmation: null,
    core: {
      schema_version: "axiom.result/1", serializer: "s", policy_version: "p", operation: "cluster",
      inputs: { raw_sha256: "a".repeat(64), dataset_sha256: "b".repeat(64), plan_sha256: "e".repeat(64), n_rows: 5, columns: [{ name: "name", kind: "text" }, { name: "pop", kind: "numeric" }, { name: "gdp", kind: "numeric" }] },
      plan: {}, warnings: [],
      result: {
        features: ["pop", "gdp"], k: 2, n_rows_total: 5, n_eligible: 4, n_excluded: 1, scaler: { kind: "standard_ddof0", mean: [1, 1], scale: [1, 1] }, solver: {}, inertia_standardized: 0.5,
        clusters: [
          { id: 0, size: 2, centroid_standardized: [0, 0], original_units: { pop: { mean: 10, min: 1, max: 20 }, gdp: { mean: -2, min: -3, max: -1 } } },
          { id: 1, size: 2, centroid_standardized: [0, 0], original_units: { pop: { mean: 90, min: 80, max: 100 }, gdp: { mean: 5, min: 4, max: 6 } } },
        ],
        postconditions: {}, diagnostics: {}, eligible_row_ordinals: [1, 2, 4, 5], assignments: [0, 0, 1, 1],
      },
    },
    ...over,
  }) as unknown as AnalysisPayload;

const members = (over: Partial<ClusterMembers> = {}): ClusterMembers => ({
  scope: "members", k: 2, n_rows_total: 5, n_eligible: 4, n_excluded: 1, cluster_counts: [2, 2], features: ["pop", "gdp"], dataset_loaded: false, label_column: null, columns: [],
  query: "", cluster: null, offset: 0, limit: 25, total_matching: 4, label_convention: "x",
  rows: [{ ordinal: 1, cluster: 0 }, { ordinal: 2, cluster: 0 }, { ordinal: 4, cluster: 1 }, { ordinal: 5, cluster: 1 }], ...over,
});

async function openCluster(bridge: FakeBridge, a = clusterAnalysis()) {
  bridge.on("list_datasets", () => ok({ active: "d1", datasets: [DATASET] }));
  bridge.on("open_saved", () => ok(a));
  await mount(bridge);
  await act(async () => holder.api!.openRecent({ result_sha256: a.result_sha256, operation: "cluster", dataset_name: "provinces.csv", n_rows: 5, created_utc: a.created_utc, source: "manual", plan: {} }));
  return a;
}

describe("Cluster membership browser", () => {
  it("lists the authoritative row numbers and clusters of a saved result without the file, and offers the matching file", async () => {
    const bridge = scriptedBridge().on("cluster_members", () => ok(members()));
    await openCluster(bridge);
    const card = (await screen.findByText("Cluster membership")).closest(".card, section, div.members-card") as HTMLElement;
    const table = await within(card).findByRole("table");
    expect(within(table).getAllByRole("row")).toHaveLength(5); // header + the four members
    expect(within(card).getByText(/Names and feature values need the matching data file/)).toBeInTheDocument();
    expect(bridge.calls.find((c) => c.op === "cluster_members")!.params).toEqual({ analysis_id: "k1", scope: "members", offset: 0, limit: 25 });
    expect(bridge.calls.some((c) => c.op === "cluster_members" && "label_column" in c.params)).toBe(false); // no identifier without the file
  });

  it("filters by cluster and switches to the left-out rows, changing only the request, never the counts shown", async () => {
    const bridge = scriptedBridge().on("cluster_members", (p) =>
      ok(p.scope === "excluded"
        ? members({ scope: "excluded", total_matching: 1, rows: [{ ordinal: 3, cluster: null }] })
        : members(p.cluster === 1 ? { cluster: 1, total_matching: 2, rows: [{ ordinal: 4, cluster: 1 }, { ordinal: 5, cluster: 1 }] } : {})),
    );
    await openCluster(bridge);
    await screen.findByText("Cluster membership");
    fireEvent.click(await screen.findByRole("button", { name: /^2 · 2$/ }));
    await waitFor(() => expect(bridge.calls.some((c) => c.op === "cluster_members" && c.params.cluster === 1)).toBe(true));
    fireEvent.click(within(screen.getByRole("radiogroup", { name: "Cluster membership" })).getByRole("radio", { name: /Left out · 1/ }));
    expect(await screen.findByText(/These rows were not assigned to any cluster/)).toBeInTheDocument();
    expect(screen.getByText(/4 rows are in clusters; 1 were left out/)).toBeInTheDocument();
  });

  it("identifies rows by a chosen column when the file is open, and never sends a name column otherwise", async () => {
    const a = clusterAnalysis({ dataset_loaded: "d1", provenance: "executed" });
    const bridge = scriptedBridge().on("plot_data", () => ok({ kind: "cluster_scatter", x: "pop", y: "gdp", features: ["pop", "gdp"], n_used: 4, n_shown: 4, sampled: false, sampling: "", points: [], centers: [], domain: {} }))
      .on("cluster_members", (p) => ok(members({ dataset_loaded: true, label_column: (p.label_column as string) ?? null, columns: [{ name: "name", kind: "text" }, { name: "pop", kind: "numeric" }], rows: [{ ordinal: 1, cluster: 0, label: "Adana", features: { pop: 10, gdp: -2 } }] })));
    await openCluster(bridge, a);
    expect(await screen.findByText("Adana")).toBeInTheDocument();
    expect(bridge.calls.find((c) => c.op === "cluster_members")!.params.label_column).toBe("name"); // the first text column by default
    expect(screen.getAllByText("−2").length).toBeGreaterThan(0); // feature values use the typographic minus
  });

  it("shows an alert, not an empty table, when the list cannot be loaded", async () => {
    await openCluster(scriptedBridge().on("cluster_members", () => err("cluster_result_invalid")));
    const alerts = await screen.findAllByRole("alert");
    expect(alerts.some((a) => a.textContent === "The membership list could not be loaded.")).toBe(true);
  });
});

describe("Reopening the source file of a saved result", () => {
  const probeFor = (name: string) => ({
    name, file_size: 100, encoding: "utf-8", bom: false, delimiter: ",", decimal: ".", needs_choice: [], header_error: null, n_columns: 2,
    sample_rows: [["a", "1"]], sample_records: 5, sample_truncated: false, notes: [],
    columns: [
      { index: 0, name: "name", proposed_kind: "text", n_sampled: 5, n_empty: 0, examples: ["a"], caution: null },
      { index: 1, name: "pop", proposed_kind: "numeric", n_sampled: 5, n_empty: 0, examples: ["1"], caution: null },
    ],
    supported: { encodings: [], delimiters: [], decimals: [], decimal_comma_requires: ";" },
  });

  it("links through the normal schema review, with the saved result's id, without activating or computing anything", async () => {
    const a = clusterAnalysis();
    const bridge = scriptedBridge()
      .on("cluster_members", () => ok(members()))
      .on("probe_csv", () => ok(probeFor("provinces.csv")))
      .on("load_matching_dataset", () => ok({ linked: true, already_open: false, dataset: { ...DATASET, active: false } }))
      .on("get_analysis", () => ok({ ...a, dataset_loaded: "d9" }));
    await openCluster(bridge, a);
    const activeBefore = holder.api!.state.activeId;
    fireEvent.click((await screen.findAllByRole("button", { name: "Open matching data file" }))[0]!);
    expect(await screen.findByText(/linked only if both its original-file hash and its typed-data hash equal/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Check and link" }));
    await waitFor(() => expect(bridge.count("load_matching_dataset")).toBe(1));
    const call = bridge.calls.find((c) => c.op === "load_matching_dataset")!;
    expect(call.params.analysis_id).toBe("k1");
    expect(call.fileId).toBe("g1");
    expect(bridge.count("load_dataset")).toBe(0);
    expect(bridge.count("activate_dataset")).toBe(0);
    await waitFor(() => expect(holder.api!.state.screen).toBe("results"));
    expect(holder.api!.state.activeId).toBe(activeBefore); // the open dataset is untouched
    expect(holder.api!.state.analyses.find((x) => x.analysis_id === "k1")!.dataset_loaded).toBe("d9");
    expect(bridge.count("confirm_run")).toBe(0);
    expect(bridge.count("create_passport")).toBe(0);
  });

  it("refuses a wrong file with the reason, keeps the saved result, and links nothing", async () => {
    const a = clusterAnalysis();
    const bridge = scriptedBridge()
      .on("cluster_members", () => ok(members()))
      .on("probe_csv", () => ok(probeFor("changed.csv")))
      .on("load_matching_dataset", () => err("dataset_mismatch", "mismatch", { raw_matches: false, logical_matches: true }));
    await openCluster(bridge, a);
    fireEvent.click((await screen.findAllByRole("button", { name: "Open matching data file" }))[0]!);
    fireEvent.click(await screen.findByRole("button", { name: "Check and link" }));
    expect(await screen.findByText(/parsed values match, but the original file bytes differ/)).toBeInTheDocument();
    expect(holder.api!.state.analyses.find((x) => x.analysis_id === "k1")!.dataset_loaded).toBeNull();
    expect(holder.api!.state.screen).toBe("dataset"); // still in the review, nothing was bound
  });

  it("does nothing when the person cancels the file picker", async () => {
    const bridge = scriptedBridge().on("cluster_members", () => ok(members()));
    bridge.pickCsv = async () => null;
    await openCluster(bridge);
    fireEvent.click((await screen.findAllByRole("button", { name: "Open matching data file" }))[0]!);
    await act(async () => undefined);
    expect(bridge.count("probe_csv")).toBe(0);
    expect(holder.api!.state.draft).toBeNull();
  });

  it("explains why a saved result has no passport and does not offer to create one", async () => {
    await openCluster(scriptedBridge().on("cluster_members", () => ok(members())));
    expect(await screen.findAllByText(/A passport needs the file and the confirmation of the original run/)).not.toHaveLength(0);
    const buttons = screen.getAllByRole("button", { name: /Create passport/ });
    expect(buttons.length).toBeGreaterThan(0);
    for (const b of buttons) expect(b).toBeDisabled();
  });
});

/* ------------------------------------------------------------------------------ E: log10 display */

const relateAnalysis = (): AnalysisPayload =>
  ({
    analysis_id: "r1", created_utc: "2026-11-29T00:00:00+00:00", provenance: "executed", dataset_name: "data.csv", dataset_loaded: "d1", source: "manual",
    operation: "relate", result_sha256: "f".repeat(64), compute_seconds: 0.001, saved: true, save_error: null, passport: null, confirmation: null,
    core: { schema_version: "axiom.result/1", serializer: "s", policy_version: "p", operation: "relate", inputs: { raw_sha256: "a".repeat(64), dataset_sha256: "b".repeat(64), plan_sha256: "e".repeat(64), n_rows: 5, columns: [] }, plan: {}, warnings: [],
      result: { x: "x", y: "y", method: "pearson", n_rows_total: 5, n_used: 5, n_excluded: 0, excluded_missing_x_only: 0, excluded_missing_y_only: 0, excluded_missing_both: 0, coefficient: -0.25, undefined: null, minimum_n: 3 } },
  }) as unknown as AnalysisPayload;
const dom = (n: number, min: number, max: number, nonPositive = 0): PlotDomain["x"] => ({ n, min, max, n_non_positive: nonPositive, log_ok: nonPositive === 0, reason: nonPositive === 0 ? null : "non_positive_values" });

async function openRelate(domain: PlotDomain | undefined) {
  const bridge = scriptedBridge()
    .on("plot_data", () => ok({ kind: "scatter", x: "x", y: "y", n_used: 5, n_shown: 5, sampled: false, sampling: "", points: [[1, 10], [10, 100], [100, 1000], [1000, 10000], [5, 50]], ...(domain ? { domain } : {}) }))
    .on("insight_get", () => err("unscripted"));
  const a = relateAnalysis();
  bridge.on("list_datasets", () => ok({ active: "d1", datasets: [DATASET] }));
  bridge.on("open_saved", () => ok(a));
  await mount(bridge);
  await act(async () => holder.api!.openRecent({ result_sha256: a.result_sha256, operation: "relate", dataset_name: "data.csv", n_rows: 5, created_utc: a.created_utc, source: "manual", plan: {} }));
  return bridge;
}
const axisGroup = (axis: "X" | "Y") => screen.findByRole("radiogroup", { name: `Scale of the ${axis} axis` });

describe("Logarithmic display axes", () => {
  it("defaults to linear and switches one axis to log10 with original-unit tick labels and an explicit note", async () => {
    const bridge = await openRelate({ x: dom(5, 1, 1000), y: dom(5, 10, 10000) });
    const x = await axisGroup("X");
    expect(within(x).getByRole("radio", { name: "Linear" })).toHaveAttribute("aria-checked", "true");
    const svgLabel = () => document.querySelector("svg.chart")!.textContent!;
    expect(svgLabel()).not.toContain("log₁₀ scale");
    fireEvent.click(within(x).getByRole("radio", { name: "Log₁₀" }));
    expect(svgLabel()).toContain("x · log₁₀ scale");
    expect(svgLabel()).not.toContain("y · log₁₀ scale"); // axes are independent
    for (const tick of ["10", "100", "1,000"]) expect(svgLabel()).toContain(tick); // powers of ten, in original units
    expect(screen.getByText("Logarithmic display only. Computed results use the original plan and values.")).toBeInTheDocument();
    expect(bridge.calls.filter((c) => c.op === "plot_data")).toHaveLength(1); // no new request, no reanalysis
    expect(holder.api!.state.analyses[0]!.result_sha256).toBe("f".repeat(64));
  });

  it("disables the log scale, with the reason, when any represented value is zero or negative", async () => {
    await openRelate({ x: dom(5, -2, 1000, 1), y: dom(5, 10, 10000) });
    const x = await axisGroup("X");
    expect(within(x).getByRole("radio", { name: "Log₁₀" })).toBeDisabled();
    expect(screen.getByText("Log scale unavailable for x: 1 values are zero or negative.")).toBeInTheDocument();
    expect(within(await axisGroup("Y")).getByRole("radio", { name: "Log₁₀" })).toBeEnabled();
  });

  it("stays linear, with the reason, when the service gave no domain (older service)", async () => {
    await openRelate(undefined);
    expect(within(await axisGroup("X")).getByRole("radio", { name: "Log₁₀" })).toBeDisabled();
    expect(screen.getAllByText(/source data is not open/).length).toBeGreaterThan(0);
  });

  it("builds powers of ten, 1-2-5 steps inside one decade, and stays finite for extreme magnitudes", () => {
    expect(logTicks(1, 1000)).toEqual([1, 10, 100, 1000]);
    expect(logTicks(3, 8)).toEqual([5]);
    expect(logTicks(10, 10)).toEqual([10]);
    const huge = logTicks(1e-300, 1e300);
    expect(huge.length).toBeLessThanOrEqual(9);
    expect(huge.every((v) => Number.isFinite(v) && v > 0)).toBe(true);
    expect(logTicks(0, 5)).toEqual([]); // never a tick for a non-positive axis
    expect(logTicks(-1, 5)).toEqual([]);
  });
});

/* ------------------------------------------------------------------------------------ G: UX fixes */

describe("Core warnings in the interface language", () => {
  it("translates only the texts the Core is known to write, and keeps everything else verbatim", () => {
    expect(classifyWarning({ code: "not_causal", detail: "a correlation coefficient does not establish causation" }).kind).toBe("fixed");
    expect(classifyWarning({ code: "not_causal", detail: "a reworded sentence" })).toEqual({ kind: "verbatim", original: "a reworded sentence" });
    expect(classifyWarning({ code: "brand_new_code", detail: "something new" }).kind).toBe("verbatim");
    expect(classifyWarning({ code: "small_sample", detail: "fewer than 10 complete pairs" })).toMatchObject({ kind: "small_sample", n: "10" });
    expect(classifyWarning({ code: "small_group", detail: "group 'İstanbul' has fewer than 5 valid values" })).toMatchObject({ kind: "small_group", group: "İstanbul", n: "5" });
    expect(classifyWarning({ code: "small_group", detail: "group \"it's\" has fewer than 5 valid values" })).toMatchObject({ kind: "small_group", group: "it's" });
    expect(classifyWarning({ code: "small_group", detail: "group İstanbul is small" }).kind).toBe("verbatim");
  });

  it("shows the Turkish text with the original one click away, and the English text as it is", async () => {
    const a = { ...relateAnalysis(), core: { ...relateAnalysis().core, warnings: [{ code: "not_causal", detail: "a correlation coefficient does not establish causation" }, { code: "weird", detail: "Core said something new" }, { code: "small_group", detail: "group 'A' has fewer than 5 valid values" }, { code: "small_group", detail: "group 'B' has fewer than 5 valid values" }] } } as AnalysisPayload;
    const bridge = scriptedBridge().on("plot_data", () => err("x")).on("insight_get", () => err("x")).on("open_saved", () => ok(a)).on("list_datasets", () => ok({ active: "d1", datasets: [DATASET] }));
    await mount(bridge);
    await act(async () => holder.api!.openRecent({ result_sha256: a.result_sha256, operation: "relate", dataset_name: "d", n_rows: 5, created_utc: a.created_utc, source: "manual", plan: {} }));
    expect(within(inspector()).getByText("a correlation coefficient does not establish causation")).toBeInTheDocument();
    await act(async () => holder.api!.setSettings({ language: "tr" }));
    expect(within(inspector()).getByText("Bir korelasyon katsayısı nedensellik göstermez.")).toBeInTheDocument();
    expect(within(inspector()).getByText("Core said something new")).toBeInTheDocument(); // unknown: verbatim, never hidden
    expect(within(inspector()).getByText("'A' grubunda 5 geçerli değerden az var.")).toBeInTheDocument();
    expect(within(inspector()).getByText("'B' grubunda 5 geçerli değerden az var.")).toBeInTheDocument(); // two warnings with one code
    expect(inspector().querySelectorAll("details.warning-original")).toHaveLength(3);
    expect(inspector().querySelector('details.warning-original [lang="en"]')!.textContent).toBe("a correlation coefficient does not establish causation");
  });
});

describe("Overview inspector for a returning person", () => {
  it("offers next actions instead of first steps", async () => {
    const item = { result_sha256: "f".repeat(64), operation: "compare", dataset_name: "provinces.csv", n_rows: 16, created_utc: "2026-11-29T00:00:00+00:00", source: "manual", plan: {} };
    await mount(scriptedBridge().on("list_recent", () => ok({ persistent: true, items: [item] })));
    await screen.findByRole("heading", { name: "Welcome back." });
    expect(within(inspector()).queryByText("First steps")).toBeNull();
    expect(within(inspector()).getByRole("heading", { name: "Next steps" })).toBeInTheDocument();
    expect(within(inspector()).getByRole("button", { name: "Continue: Compare" })).toBeInTheDocument();
  });

  it("keeps first steps on a first run", async () => {
    await mount(scriptedBridge());
    expect(within(inspector()).getByText("First steps")).toBeInTheDocument();
  });
});

describe("AX-01 activity ownership", () => {
  it("a late completion can never clear a newer request", async () => {
    await mount(scriptedBridge());
    let a = 0;
    let b = 0;
    act(() => (a = holder.api!.beginAx01Activity("planning")));
    act(() => (b = holder.api!.beginAx01Activity("insight")));
    expect(holder.api!.state.ax01Activity).toMatchObject({ id: b, kind: "insight" });
    act(() => holder.api!.endAx01Activity(a)); // the older request finishes late
    expect(holder.api!.state.ax01Activity).toMatchObject({ id: b });
    act(() => holder.api!.endAx01Activity(b));
    expect(holder.api!.state.ax01Activity).toBeNull();
    act(() => holder.api!.endAx01Activity(b)); // ending twice is harmless
    expect(holder.api!.state.ax01Activity).toBeNull();
  });

  it("clears the status when the planner request ends in a bridge failure instead of staying 'working'", async () => {
    const bridge = scriptedBridge()
      .on("list_datasets", () => ok({ active: "d1", datasets: [DATASET] }))
      .on("ax01_status", () => ok(ax01Status("ready")))
      .on("ax01_propose", () => Promise.reject(new Error("bridge failure")));
    await mount(bridge);
    await waitFor(() => expect(holder.api!.state.activeId).toBe("d1"));
    await act(async () => holder.api!.proposeAx01("relate x and y"));
    expect(holder.api!.state.ax01Activity).toBeNull();
  });
});
