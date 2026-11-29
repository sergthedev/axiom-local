import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useEffect } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "../App";
import { StudioProvider, useStudio } from "../state/studio";
import type { StudioApi } from "../state/studio";
import { DATASET, FakeBridge, HELLO, VIEW, err, ok, scriptedBridge } from "./fakeBridge";

afterEach(cleanup);

const holder: { api: StudioApi | null } = { api: null };
/** Exposes the controller to the test so it can call actions the way a handler would. */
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
const probe = (over: Record<string, unknown> = {}) => ({
  name: "data.csv", file_size: 100, encoding: "utf-8", bom: false, delimiter: ",", decimal: ".", needs_choice: [],
  header_error: null, n_columns: 3, sample_rows: [["a", "1.5", "2.5"]], sample_records: 10, sample_truncated: false, notes: [],
  columns: [
    { index: 0, name: "group", proposed_kind: "text", n_sampled: 10, n_empty: 0, examples: ["a"], caution: null },
    { index: 1, name: "x", proposed_kind: "numeric", n_sampled: 10, n_empty: 1, examples: ["1.5"], caution: null },
    { index: 2, name: "y", proposed_kind: "numeric", n_sampled: 10, n_empty: 0, examples: ["2.5"], caution: null },
  ],
  supported: { encodings: [], delimiters: [], decimals: [], decimal_comma_requires: ";" },
  ...over,
});

async function openDataset(bridge: FakeBridge) {
  bridge.on("probe_csv", () => ok(probe()));
  bridge.on("load_dataset", () => ok(DATASET));
  bridge.on("list_datasets", () => ok({ active: "d1", datasets: [DATASET] }));
  bridge.on("preview_rows", () => ok({ offset: 0, n_rows: 10, rows: [["a", 1.5, 2.5]], first_ordinal: 1 }));
  await mount(bridge);
  await act(async () => holder.api!.importGrant({ file_id: "g1", name: "data.csv" }));
  await act(async () => holder.api!.confirmImport());
}

describe("engine readiness is shown separately and truthfully", () => {
  it("reports ready only after the service answered hello", async () => {
    const bridge = scriptedBridge();
    await mount(bridge);
    expect(screen.getAllByText(/Backend: Ready/).length).toBeGreaterThan(0);
    expect(bridge.count("hello")).toBe(1);
  });
  it("shows the engine as failed when the service never answers, and never invents data", async () => {
    const bridge = new FakeBridge().on("hello", () => err("service_unavailable"));
    bridge.status = async () => ({ state: "failed", detail: "python_not_found", restarts: 0, last_messages: [] });
    render(<StudioProvider bridge={bridge}><Spy /><App skipIntro /></StudioProvider>);
    await waitFor(() => expect(holder.api!.state.engine).toBe("failed"));
    expect(screen.getAllByText(/Backend: Unavailable/).length).toBeGreaterThan(0);
    expect(holder.api!.state.datasets).toEqual([]);
    expect(holder.api!.state.analyses).toEqual([]);
  });
});

describe("schema review: nothing is guessed", () => {
  it("cannot confirm an ambiguous decimal until the person chooses", async () => {
    const bridge = scriptedBridge();
    bridge.on("probe_csv", (p) => ok(probe(p.decimal ? { decimal: p.decimal, delimiter: ";", needs_choice: [] } : { delimiter: ";", decimal: null, needs_choice: ["decimal"], notes: [{ code: "ambiguous_decimal", dot: 1, comma: 1 }] })));
    await mount(bridge);
    await act(async () => holder.api!.importGrant({ file_id: "g1", name: "data.csv" }));
    const confirm = screen.getByRole("button", { name: /Confirm schema and load/ });
    expect(confirm).toBeDisabled();
    expect(screen.getByText(/Choose a decimal mark/)).toBeInTheDocument();
    expect(screen.getByText(/nothing is assumed/)).toBeInTheDocument();
    await act(async () => holder.api!.updateDraft({ decimal: "," }));
    expect(bridge.calls.filter((c) => c.op === "probe_csv").pop()?.params).toEqual({ delimiter: ";", decimal: "," });
    expect(screen.getByRole("button", { name: /Confirm schema and load/ })).toBeEnabled();
  });
  it("sends the confirmed column types and the chosen profile to the service", async () => {
    const bridge = scriptedBridge();
    await openDataset(bridge);
    const load = bridge.calls.find((c) => c.op === "load_dataset")!;
    expect(load.fileId).toBe("g1");
    expect(load.params).toEqual({
      profile: { encoding: "utf-8", delimiter: ",", decimal: ".", columns: [{ name: "group", kind: "text" }, { name: "x", kind: "numeric" }, { name: "y", kind: "numeric" }] },
    });
    expect(Object.keys(load.params)).not.toContain("path");
  });
  it("lets the person override a proposed column type before loading", async () => {
    const bridge = scriptedBridge();
    bridge.on("probe_csv", () => ok(probe()));
    bridge.on("load_dataset", () => ok(DATASET));
    await mount(bridge);
    await act(async () => holder.api!.importGrant({ file_id: "g1", name: "data.csv" }));
    await act(async () => holder.api!.updateDraft({ kind: ["x", "text"] }));
    await act(async () => holder.api!.confirmImport());
    const profile = bridge.calls.find((c) => c.op === "load_dataset")!.params.profile as { columns: { name: string; kind: string }[] };
    expect(profile.columns.find((c) => c.name === "x")?.kind).toBe("text");
  });
  it("shows the engine's structured error for a malformed file and keeps the review open", async () => {
    const bridge = scriptedBridge();
    bridge.on("probe_csv", () => ok(probe()));
    bridge.on("load_dataset", () => err("record_width", "bad row", { record_ordinal: 7, expected: 3, found: 2 }));
    await mount(bridge);
    await act(async () => holder.api!.importGrant({ file_id: "g1", name: "data.csv" }));
    await act(async () => holder.api!.confirmImport());
    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText(/different number of fields/)).toBeInTheDocument();
    expect(within(alert).getByText(/record_width/)).toBeInTheDocument();
    expect(within(alert).getByText(/record_ordinal=7/)).toBeInTheDocument();
    expect(holder.api!.state.draft).not.toBeNull();
    expect(holder.api!.state.datasets).toEqual([]);
  });
});

describe("the Guard preview and the single confirmation", () => {
  const review = (over = {}) => ({ status: "awaiting_confirmation", code: null, reason: null, details: {}, confirmation: { ...VIEW, ...over } });
  async function withPreview() {
    const bridge = scriptedBridge();
    bridge.on("propose_plan", () => ok(review()));
    await openDataset(bridge);
    await act(async () => holder.api!.propose({ operation: "relate", x: "x", y: "y", method: "pearson" }));
    act(() => holder.api!.go("builder"));
    return bridge;
  }

  it("renders what the Guard returned and computes nothing before confirmation", async () => {
    const bridge = await withPreview();
    expect(screen.getByText(/Review before running/)).toBeInTheDocument();
    expect(screen.getByText(/Nothing has been computed yet/)).toBeInTheDocument();
    expect(screen.getByText("axiom.policy/1 · axiom.guard-policy/2")).toBeInTheDocument();
    expect(bridge.count("confirm_run")).toBe(0);
  });

  it("ignores a synthetic (untrusted) click on Run: approval is never synthesized", async () => {
    const bridge = await withPreview();
    fireEvent.click(screen.getByRole("button", { name: /Run analysis/ })); // isTrusted === false
    await new Promise((r) => setTimeout(r, 20));
    expect(bridge.count("confirm_run")).toBe(0);
    await act(async () => holder.api!.runPlan({ isTrusted: false }));
    expect(bridge.count("confirm_run")).toBe(0);
  });

  it("submits exactly the token and digest the service issued, once, and shows the result", async () => {
    const bridge = await withPreview();
    const analysis = {
      analysis_id: "a1", created_utc: "2026-11-29T00:00:00+00:00", provenance: "executed", dataset_name: "data.csv", dataset_loaded: "d1", source: "manual",
      operation: "relate", result_sha256: "f".repeat(64), compute_seconds: 0.001, saved: true, save_error: null, passport: null, confirmation: VIEW,
      core: { schema_version: "axiom.result/1", serializer: "s", policy_version: "p", operation: "relate", inputs: { raw_sha256: "a".repeat(64), dataset_sha256: "b".repeat(64), plan_sha256: "e".repeat(64), n_rows: 10, columns: [] }, plan: {}, warnings: [{ code: "not_causal", detail: "a correlation coefficient does not establish causation" }],
        result: { x: "x", y: "y", method: "pearson", n_rows_total: 10, n_used: 9, n_excluded: 1, excluded_missing_x_only: 1, excluded_missing_y_only: 0, excluded_missing_both: 0, coefficient: 0.5, undefined: null, minimum_n: 3 } },
    };
    let release: () => void = () => undefined;
    bridge.on("confirm_run", () => new Promise((resolve) => { release = () => resolve(ok(analysis)); }));
    bridge.on("plot_data", () => ok({ kind: "scatter", x: "x", y: "y", n_used: 1, n_shown: 1, sampled: false, sampling: "", points: [[1, 2]] }));
    let first!: Promise<void>;
    await act(async () => {
      first = holder.api!.runPlan({ isTrusted: true });
      await holder.api!.runPlan({ isTrusted: true }); // a double click while running
    });
    expect(bridge.count("confirm_run")).toBe(1);
    expect(bridge.calls.find((c) => c.op === "confirm_run")!.params).toEqual({ dataset_id: "d1", token: VIEW.token, digest: VIEW.confirmation_digest });
    await act(async () => { release(); await first; });
    await waitFor(() => expect(holder.api!.state.screen).toBe("results"));
    expect(screen.getByText("0.5")).toBeInTheDocument();
    expect(screen.getAllByText(/does not establish causation/).length).toBeGreaterThanOrEqual(1); // headline (and the engine warning in the inspector when it is open)
    expect(holder.api!.state.review).toBeNull();
  });

  it("shows the Guard's refusal for a consumed or stale preview and drops the preview", async () => {
    const bridge = await withPreview();
    bridge.on("confirm_run", () => err("preview_consumed", "preview can no longer be used"));
    await act(async () => holder.api!.runPlan({ isTrusted: true }));
    expect(await screen.findByText(/already run once/)).toBeInTheDocument();
    expect(holder.api!.state.review).toBeNull();
    expect(holder.api!.state.analyses).toEqual([]);
    expect(holder.api!.state.running).toBe(false);
  });

  it("switching dataset discards the interface's copy of the preview", async () => {
    const bridge = await withPreview();
    bridge.on("activate_dataset", () => ok(DATASET));
    await act(async () => holder.api!.activateDataset("d2"));
    expect(holder.api!.state.review).toBeNull();
  });

  it("discarding tells the Guard to cancel the token", async () => {
    const bridge = await withPreview();
    bridge.on("cancel_preview", () => ok({ cancelled: true }));
    await act(async () => holder.api!.discardPlan());
    expect(bridge.calls.find((c) => c.op === "cancel_preview")!.params).toEqual({ dataset_id: "d1", token: VIEW.token });
    expect(holder.api!.state.review).toBeNull();
  });

  it("an edited plan goes through the Guard's edit, which supersedes the old preview", async () => {
    const bridge = await withPreview();
    bridge.on("edit_plan", () => ok(review({ token: "U".repeat(32) })));
    act(() => holder.api!.editPlan());
    await act(async () => holder.api!.propose({ operation: "relate", x: "x", y: "y", method: "spearman" }));
    expect(bridge.count("edit_plan")).toBe(1);
    expect(bridge.calls.find((c) => c.op === "edit_plan")!.params.token).toBe(VIEW.token);
    expect(holder.api!.state.review?.review.confirmation?.token).toBe("U".repeat(32));
  });

  it("shows a binding refusal as a refusal, not as a plan", async () => {
    const bridge = scriptedBridge();
    bridge.on("propose_plan", () => ok({ status: "binding_rejected", code: "wrong_column_kind", reason: null, details: {}, confirmation: null }));
    await openDataset(bridge);
    await act(async () => holder.api!.propose({ operation: "relate", x: "group", y: "y", method: "pearson" }));
    act(() => holder.api!.go("builder"));
    expect(await screen.findByText(/wrong type for this operation/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Run analysis/ })).toBeNull();
  });
});

describe("modes", () => {
  it("AX-01 is visibly not connected and its mode cannot be selected", async () => {
    const bridge = scriptedBridge();
    await openDataset(bridge);
    act(() => holder.api!.go("builder"));
    const ax = await screen.findByRole("radio", { name: "AX-01" });
    expect(ax).toBeDisabled();
    expect(screen.getAllByText(/Not connected/).length).toBeGreaterThan(0);
  });
});

describe("language and theme", () => {
  it("switches to Turkish through the settings call and translates the interface", async () => {
    const bridge = scriptedBridge();
    await mount(bridge);
    await act(async () => holder.api!.setSettings({ language: "tr" }));
    expect(screen.getByText(/Arka uç: Hazır/)).toBeInTheDocument();
    expect(bridge.calls.find((c) => c.op === "set_settings")!.params).toEqual({ patch: { language: "tr" } });
    expect(document.documentElement.lang).toBe("tr");
    expect(HELLO.settings.language).toBe("en");
  });
  it("applies the theme token set to the document", async () => {
    await mount(scriptedBridge());
    await act(async () => holder.api!.setSettings({ theme: "light" }));
    expect(document.documentElement.dataset.theme).toBe("light");
  });
});

describe("drag and drop", () => {
  it("imports a granted dropped file and tells the person about a rejected one", async () => {
    const bridge = scriptedBridge();
    bridge.on("probe_csv", () => ok(probe()));
    await mount(bridge);
    await act(async () => bridge.dropListeners.forEach((cb) => cb({ file_id: "gdrop", name: "d.csv" })));
    await waitFor(() => expect(holder.api!.state.draft?.grant.file_id).toBe("gdrop"));
    await act(async () => bridge.dropListeners.forEach((cb) => cb({ name: "x.xlsx", rejected: true })));
    expect(await screen.findByText(/Only .csv text files/)).toBeInTheDocument();
  });
});
