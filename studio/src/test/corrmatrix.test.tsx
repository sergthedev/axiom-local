import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useEffect } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "../App";
import type { CorrMatrixResult } from "../bridge/types";
import { CorrMatrixView, cellTone, matrixPairs, sortPairs } from "../components/CorrMatrix";
import { StudioProvider, useStudio } from "../state/studio";
import type { StudioApi } from "../state/studio";
import { DATASET, FakeBridge, VIEW, err, ok, scriptedBridge } from "./fakeBridge";

/**
 * Correlation matrix interface (Issue #34). TEST DOUBLE payloads only: they check what the interface shows and sends.
 * No payload here is an analysis result; the numbers are invented to exercise the display.
 */
afterEach(cleanup);

const holder: { api: StudioApi | null } = { api: null };
function Spy() {
  const value = useStudio();
  useEffect(() => {
    holder.api = value;
  });
  return null;
}
async function mount(bridge: FakeBridge, child: React.ReactNode = <App skipIntro />) {
  render(
    <StudioProvider bridge={bridge}>
      <Spy />
      {child}
    </StudioProvider>,
  );
  await waitFor(() => expect(holder.api!.state.engine).toBe("ready"));
}

const RESULT: CorrMatrixResult = {
  result_version: "axiom.result.corr_matrix/1",
  method_id: "relate.corr_matrix",
  method: "pearson",
  missing: "pairwise",
  columns: ["a", "b", "c"],
  n_rows_total: 10,
  minimum_n: 3,
  coefficients: [
    [1, 0.25, -0.75],
    [0.25, 1, null],
    [-0.75, null, null],
  ],
  n: [
    [10, 9, 8],
    [9, 9, 2],
    [8, 2, 8],
  ],
  undefined: [
    [null, null, null],
    [null, null, { code: "insufficient_data", columns: [] }],
    [null, { code: "insufficient_data", columns: [] }, { code: "constant_input", columns: ["c"] }],
  ],
  per_column: [
    { name: "a", n_valid: 10, n_missing: 0 },
    { name: "b", n_valid: 9, n_missing: 1 },
    { name: "c", n_valid: 8, n_missing: 2 },
  ],
  listwise: null,
  psd_diagnostic: { status: "not_computed", reason: "matrix_has_undefined_cells", min_eigenvalue: null, tolerance: null, classification: null },
};

describe("correlation matrix helpers", () => {
  it("maps a coefficient to a fixed [-1, 1] scale and keeps undefined apart from 0", () => {
    expect(cellTone(null)).toEqual({ sign: "null", strength: 0 });
    expect(cellTone(0)).toEqual({ sign: "zero", strength: 0 });
    expect(cellTone(-0.5)).toEqual({ sign: "neg", strength: 0.5 });
    expect(cellTone(0.2).strength).toBe(0.2); // not rescaled to the observed range
  });

  it("lists each off-diagonal pair once and sorts undefined pairs last", () => {
    const pairs = matrixPairs(RESULT);
    expect(pairs.map((p) => `${p.x}-${p.y}`)).toEqual(["a-b", "a-c", "b-c"]);
    expect(sortPairs(pairs, "abs_desc").map((p) => p.value)).toEqual([-0.75, 0.25, null]);
    expect(sortPairs(pairs, "value_desc").map((p) => p.value)).toEqual([0.25, -0.75, null]);
    expect(sortPairs(pairs, "value_asc").map((p) => p.value)).toEqual([-0.75, 0.25, null]);
    expect(sortPairs(pairs, "n_asc").map((p) => p.n)).toEqual([2, 8, 9]);
    expect(sortPairs(pairs, "original")).toEqual(pairs);
  });
});

describe("correlation matrix view", () => {
  it("renders an accessible table with the stored values, the counts and undefined cells", async () => {
    await mount(scriptedBridge(), <CorrMatrixView result={RESULT} />);
    const heat = document.querySelector("table.cm-heat") as HTMLElement;
    expect(within(heat).getAllByRole("columnheader")).toHaveLength(3);
    expect(within(heat).getAllByRole("rowheader")).toHaveLength(3);
    expect(within(heat).getByLabelText("a and c: −0.75, 8 rows")).toBeInTheDocument();
    const undef = within(heat).getByLabelText(/b and c: undefined \(fewer than 3 rows with both values\), 2 rows/);
    expect(undef.className).toContain("cm-null");
    expect(undef.textContent).toContain("—");
    expect(screen.getByText(/does not establish causation|not causal|causation/i)).toBeInTheDocument();
  });

  it("re-orders the pair table on request, keeping undefined pairs last", async () => {
    await mount(scriptedBridge(), <CorrMatrixView result={RESULT} />);
    const rows = () => Array.from(document.querySelectorAll("table.cm-pairs tbody tr")).map((r) => r.querySelector("td")!.textContent);
    expect(rows()).toEqual(["a × c", "a × b", "b × c"]);
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "value_desc" } });
    expect(rows()).toEqual(["a × b", "a × c", "b × c"]);
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "n_asc" } });
    expect(rows()).toEqual(["b × c", "a × c", "a × b"]);
  });
});

describe("correlation matrix builder", () => {
  async function openBuilder(bridge: FakeBridge) {
    const ds = {
      ...DATASET,
      columns: [...DATASET.columns, { id: "c4", name: "z", display_name: "z", kind: "numeric", n_missing: 0, n_distinct: null }],
      n_columns: 4,
    };
    bridge.on("list_datasets", () => ok({ active: "d1", datasets: [ds] }));
    bridge.on("preview_rows", () => ok({ offset: 0, n_rows: 1, rows: [["a", 1, 2, 3]], first_ordinal: 1 }));
    await mount(bridge);
    await waitFor(() => expect(holder.api!.state.activeId).toBe("d1"));
    act(() => holder.api!.go("builder"));
    fireEvent.click(await screen.findByRole("radio", { name: /Correlation matrix/ }));
  }

  it("requires an explicit missing-value policy before a plan can be reviewed", async () => {
    const bridge = scriptedBridge();
    await openBuilder(bridge);
    expect(screen.getByText(/Choose a missing-value policy/)).toBeInTheDocument();
    const review = screen.getByRole("button", { name: /Review/ });
    expect(review).toBeDisabled();
    const group = screen.getByRole("radiogroup", { name: "Missing values" });
    expect(within(group).getAllByRole("radio").every((r) => r.getAttribute("aria-checked") === "false")).toBe(true);
    bridge.on("propose_plan", () => ok({ status: "binding_rejected", code: "wrong_column_kind", reason: null, details: {}, confirmation: null }));
    fireEvent.click(within(group).getByRole("radio", { name: /Listwise/ }));
    expect(review).not.toBeDisabled();
    fireEvent.click(review);
    await waitFor(() => expect(bridge.count("propose_plan")).toBe(1));
    expect(bridge.calls.find((c) => c.op === "propose_plan")!.params.plan).toEqual({ operation: "corr_matrix", columns: ["x", "y", "z"], method: "pearson", missing: "listwise" });
  });

  it("offers Stop while a confirmed matrix runs, and Stop asks the service to cancel", async () => {
    const view = {
      ...VIEW,
      operation: "corr_matrix",
      columns: [
        { role: "column", id: "c2", name: "x", kind: "numeric" },
        { role: "column", id: "c3", name: "y", kind: "numeric" },
      ],
      parameters: { method: "pearson", missing: "pairwise" },
      plan: { schema_version: "axiom.plan/1", operation: "corr_matrix", columns: ["x", "y"], method: "pearson", missing: "pairwise" },
    };
    const bridge = scriptedBridge();
    bridge.on("list_datasets", () => ok({ active: "d1", datasets: [DATASET] }));
    bridge.on("preview_rows", () => ok({ offset: 0, n_rows: 1, rows: [["a", 1, 2]], first_ordinal: 1 }));
    bridge.on("propose_plan", () => ok({ status: "awaiting_confirmation", code: null, reason: null, details: {}, confirmation: view }));
    bridge.on("preview_eligibility", () => new Promise(() => undefined));
    let release: () => void = () => undefined;
    bridge.on("confirm_run", () => new Promise((resolve) => { release = () => resolve(err("cancelled")); }));
    bridge.on("cancel_run", () => ok({ cancelled: true }));
    await mount(bridge);
    await waitFor(() => expect(holder.api!.state.activeId).toBe("d1"));
    await act(async () => holder.api!.propose({ operation: "corr_matrix", columns: ["x", "y"], method: "pearson", missing: "pairwise" }));
    act(() => holder.api!.go("builder"));
    expect(screen.queryByRole("button", { name: "Stop" })).toBeNull();
    let running!: Promise<void>;
    act(() => {
      running = holder.api!.runPlan({ isTrusted: true });
    });
    fireEvent.click(await screen.findByRole("button", { name: "Stop" }));
    await waitFor(() => expect(bridge.count("cancel_run")).toBe(1));
    await act(async () => { release(); await running; });
    expect(holder.api!.state.running).toBe(false);
    expect(holder.api!.state.analyses).toEqual([]);
  });
});
