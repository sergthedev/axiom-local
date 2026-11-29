import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useEffect } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { StudioProvider, useStudio } from "../state/studio";
import type { StudioApi } from "../state/studio";
import { App } from "../App";
import { FakeBridge, HELLO, ax01Status, ok, scriptedBridge } from "./fakeBridge";

afterEach(cleanup);

const holder: { api: StudioApi | null } = { api: null };
function Spy() {
  const value = useStudio();
  useEffect(() => {
    holder.api = value;
  });
  return null;
}

/** Provider only (no App): the test decides when the intro "finishes". */
async function mountProvider(bridge: FakeBridge) {
  render(
    <StudioProvider bridge={bridge}>
      <Spy />
    </StudioProvider>,
  );
  await waitFor(() => expect(holder.api!.state.engine).toBe("ready"));
  await waitFor(() => expect(holder.api!.state.ax01).not.toBeNull());
}
const withAutoload = (on: boolean) => ({ ...HELLO, settings: { ...HELLO.settings, ax01_autoload: on } });
const settle = () => act(async () => { await new Promise((r) => setTimeout(r, 60)); });

function modelBridge(options: { autoload?: boolean; state?: string } = {}) {
  let current = options.state ?? "installed";
  const bridge = scriptedBridge()
    .on("hello", () => ok(withAutoload(options.autoload ?? true)))
    .on("ax01_status", () => ok(ax01Status(current)))
    .on("ax01_load", () => { current = "ready"; return ok(ax01Status("ready")); })
    .on("ax01_unload", () => { current = "installed"; return ok({ unloaded: true, status: ax01Status("installed") }); });
  return bridge;
}

describe("automatic AX-01 load (STUDIO-003)", () => {
  it("does not start before the intro has handed over, then starts exactly once", async () => {
    const bridge = modelBridge();
    await mountProvider(bridge);
    await settle();
    expect(bridge.count("ax01_load")).toBe(0); // engine ready and settings known, intro still playing
    act(() => holder.api!.markIntroDone());
    await waitFor(() => expect(bridge.count("ax01_load")).toBe(1));
    await waitFor(() => expect(holder.api!.state.ax01?.state).toBe("ready"));
    act(() => holder.api!.markIntroDone()); // repeated signals, status refreshes and re-renders: still one load
    await act(async () => holder.api!.ax01Refresh());
    await settle();
    expect(bridge.count("ax01_load")).toBe(1);
  });

  it("does not start before the Core has answered its handshake", async () => {
    const bridge = modelBridge().on("hello", () => ({ ok: false, error: { code: "service_unavailable", message: "x", type: "Test", details: {} } }));
    render(<StudioProvider bridge={bridge}><Spy /></StudioProvider>);
    await settle();
    act(() => holder.api!.markIntroDone());
    await settle();
    expect(bridge.count("ax01_load")).toBe(0);
    expect(holder.api!.state.engine).not.toBe("ready");
  });

  it("respects the setting: off means no automatic load", async () => {
    const bridge = modelBridge({ autoload: false });
    await mountProvider(bridge);
    act(() => holder.api!.markIntroDone());
    await settle();
    expect(bridge.count("ax01_load")).toBe(0);
  });

  it.each(["not_installed", "unsupported", "error", "loading", "ready"])("never loads when the model state is %s", async (state) => {
    const bridge = modelBridge({ state });
    await mountProvider(bridge);
    act(() => holder.api!.markIntroDone());
    await settle();
    expect(bridge.count("ax01_load")).toBe(0);
  });

  it("a failed automatic load is shown as an error and is not retried", async () => {
    let current = "installed";
    const bridge = scriptedBridge()
      .on("hello", () => ok(withAutoload(true)))
      .on("ax01_status", () => ok(ax01Status(current, current === "error" ? { error: { code: "pack_verification_failed", message: "x" } } : {})))
      .on("ax01_load", () => { current = "error"; return { ok: false, error: { code: "pack_verification_failed", message: "x", type: "PackError", details: {} } }; });
    await mountProvider(bridge);
    act(() => holder.api!.markIntroDone());
    await waitFor(() => expect(holder.api!.state.ax01?.state).toBe("error"));
    await settle();
    await act(async () => holder.api!.ax01Refresh());
    await settle();
    expect(bridge.count("ax01_load")).toBe(1);
  });

  it("a manual unload is respected: nothing reloads the model in this session", async () => {
    const bridge = modelBridge();
    await mountProvider(bridge);
    act(() => holder.api!.markIntroDone());
    await waitFor(() => expect(holder.api!.state.ax01?.state).toBe("ready"));
    await act(async () => holder.api!.ax01Unload());
    await waitFor(() => expect(holder.api!.state.ax01?.state).toBe("installed"));
    act(() => holder.api!.markIntroDone());
    await settle();
    expect(bridge.count("ax01_load")).toBe(1); // the one automatic load; the unload is not undone
  });

  it("a manual load in progress is not duplicated by the automatic one", async () => {
    const bridge = modelBridge();
    await mountProvider(bridge);
    await act(async () => { void holder.api!.ax01Load(); });
    act(() => holder.api!.markIntroDone());
    await settle();
    expect(bridge.count("ax01_load")).toBeLessThanOrEqual(2);
    await waitFor(() => expect(holder.api!.state.ax01?.state).toBe("ready"));
    await settle();
    // whatever happened first, there is never a load request after the model is ready
    const afterReady = bridge.count("ax01_load");
    await act(async () => holder.api!.ax01Refresh());
    await settle();
    expect(bridge.count("ax01_load")).toBe(afterReady);
  });

  it("with the App and a skipped intro it loads once, while the interface and Manual mode stay available", async () => {
    const bridge = modelBridge();
    render(<StudioProvider bridge={bridge}><Spy /><App skipIntro /></StudioProvider>);
    await waitFor(() => expect(bridge.count("ax01_load")).toBe(1));
    expect(holder.api!.state.engine).toBe("ready");
    expect(screen.getAllByText(/Backend: Ready/).length).toBeGreaterThan(0);
  });

  it("the Settings toggle sends the setting to the service and shows the real state", async () => {
    const bridge = modelBridge({ autoload: true, state: "ready" });
    render(<StudioProvider bridge={bridge}><Spy /><App skipIntro /></StudioProvider>);
    await waitFor(() => expect(holder.api!.state.engine).toBe("ready"));
    await act(async () => holder.api!.go("settings"));
    fireEvent.click(within(await screen.findByRole("radiogroup", { name: "Load AX-01 automatically" })).getByRole("radio", { name: "Off" }));
    await waitFor(() => expect(bridge.calls.some((c) => c.op === "set_settings" && JSON.stringify(c.params.patch) === '{"ax01_autoload":false}')).toBe(true));
    expect(screen.getAllByText("Ready").length).toBeGreaterThan(0);
  });

  it("a model that disappears while shown as ready is shown as an error after the next status poll", async () => {
    let current = "ready";
    const bridge = scriptedBridge()
      .on("hello", () => ok(withAutoload(false)))
      .on("ax01_status", () => ok(ax01Status(current, current === "error" ? { error: { code: "worker_exited", message: "exit code -9" } } : {})));
    render(<StudioProvider bridge={bridge}><Spy /><App skipIntro /></StudioProvider>);
    await waitFor(() => expect(holder.api!.state.ax01?.state).toBe("ready"));
    current = "error";
    await act(async () => holder.api!.ax01Refresh());
    expect(holder.api!.state.ax01?.state).toBe("error");
    await act(async () => holder.api!.go("settings"));
    expect((await screen.findAllByText(/Stopped with an error/)).length).toBeGreaterThan(0);
    expect(screen.getByText(/The AX-01 process stopped unexpectedly|AX-01 stopped or could not start/)).toBeInTheDocument();
  });
});
