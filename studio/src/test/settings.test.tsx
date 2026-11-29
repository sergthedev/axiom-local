import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useEffect } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { ScreenBoundary } from "../components/ScreenBoundary";
import { Environment } from "../screens/PassportsScreen";
import { StudioProvider, useStudio } from "../state/studio";
import type { StudioApi } from "../state/studio";
import { boolOrNull, textOrNull } from "../lib/format";
import { DATASET, FakeBridge, ax01Status, ok, scriptedBridge } from "./fakeBridge";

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
const unavailable = (reason = "package is not running from a source checkout") => ({ status: "unavailable", reason });

/** The shape the PACKAGED engine returns (captured from the bundled runtime): commit and dirty are markers, not values. */
const PACKAGED_ENGINE = {
  axiom_version: "0.0.0",
  python: "3.12.16",
  implementation: "CPython",
  os: "macOS-27.0.1-arm64-arm-64bit",
  machine: "arm64",
  packages: { "axiom-local": "0.0.0", numpy: "2.5.5" },
  numerical_backend: {},
  code: { commit: unavailable(), dirty: unavailable(), package_files_sha256: "a".repeat(64), lock_sha256: unavailable() },
  threads: {},
  persistence: { available: true },
};

async function openSettings(bridge: FakeBridge) {
  await mount(bridge);
  await act(async () => holder.api!.go("settings"));
  return screen.findByRole("heading", { level: 1, name: /Settings|Ayarlar/ });
}

describe("Settings opens in the packaged engine's real shape (STUDIO-003 root cause)", () => {
  it("does not throw on the unavailable markers the packaged Core reports for commit and dirty", async () => {
    const bridge = scriptedBridge().on("engine_status", () => ok(PACKAGED_ENGINE));
    const errors = vi.spyOn(console, "error").mockImplementation(() => undefined);
    await openSettings(bridge);
    await waitFor(() => expect(bridge.count("engine_status")).toBeGreaterThan(0));
    expect(await screen.findByText("unavailable")).toBeInTheDocument();
    expect(screen.queryByTestId("screen-error")).toBeNull();
    expect(errors).not.toHaveBeenCalled();
    errors.mockRestore();
  });
  it("still shows a real commit from a source checkout, with the dirty flag", async () => {
    const bridge = scriptedBridge().on("engine_status", () => ok({ ...PACKAGED_ENGINE, code: { commit: "0123456789abcdef", dirty: true } }));
    await openSettings(bridge);
    expect(await screen.findByText("0123456789ab (+)")).toBeInTheDocument();
  });
  it("survives an engine status with missing optional fields", async () => {
    const bridge = scriptedBridge().on("engine_status", () => ok({ axiom_version: "0.0.0", python: "3.12", implementation: "CPython", os: "x", machine: "arm64" }));
    await openSettings(bridge);
    await waitFor(() => expect(bridge.count("engine_status")).toBeGreaterThan(0));
    expect(screen.queryByTestId("screen-error")).toBeNull();
  });
  it("the Passports environment block renders markers and plain values", () => {
    const wrap = (env: Parameters<typeof Environment>[0]["env"]) => (
      <StudioProvider bridge={scriptedBridge()}>
        <Environment env={env} />
      </StudioProvider>
    );
    render(wrap({ python: "3.12", os: "macOS", machine: "arm64", packages: { numpy: "2.5.5" }, code: { commit: unavailable(), dirty: unavailable() } }));
    expect(screen.getAllByText("unavailable").length).toBe(2);
    cleanup();
    render(wrap({ python: "3.12", os: "macOS", machine: "arm64", packages: {}, code: { commit: "abcdef0123456789", dirty: false } }));
    expect(screen.getByText("abcdef012345")).toBeInTheDocument();
  });
  it("the value helpers never throw on markers, objects or null", () => {
    expect(textOrNull(unavailable())).toBeNull();
    expect(textOrNull(null)).toBeNull();
    expect(textOrNull("abc")).toBe("abc");
    expect(boolOrNull(unavailable())).toBeNull();
    expect(boolOrNull(false)).toBe(false);
  });
});

describe("Settings stays usable in every situation", () => {
  it.each(["not_installed", "unsupported", "installed", "installing", "verifying", "loading", "ready", "busy", "unloading", "error"])("opens with AX-01 %s", async (state) => {
    const extra = state === "error" ? { error: { code: "worker_crashed", message: "x" } } : {};
    const bridge = scriptedBridge().on("ax01_status", () => ok(ax01Status(state, extra)));
    await openSettings(bridge);
    expect(screen.queryByTestId("screen-error")).toBeNull();
    expect(screen.getAllByText(/AX-01/).length).toBeGreaterThan(0);
  });
  it("opens with an AX-01 status missing optional fields or in an unknown state", async () => {
    const bridge = scriptedBridge().on("ax01_status", () => ok({ state: "mystery", pack: { pack_id: "p", pack_version: "1" }, limits: undefined }));
    await openSettings(bridge);
    expect(screen.queryByTestId("screen-error")).toBeNull();
  });
  it("opens with no dataset and with a dataset, in English and in Turkish, with the sidebar collapsed", async () => {
    const bridge = scriptedBridge().on("list_datasets", () => ok({ active: "d1", datasets: [DATASET] }));
    await openSettings(bridge);
    await act(async () => holder.api!.setSettings({ left_collapsed: true, language: "tr" }));
    await act(async () => holder.api!.go("overview"));
    await act(async () => holder.api!.go("settings"));
    expect(await screen.findByRole("heading", { level: 1, name: "Ayarlar" })).toBeInTheDocument();
    expect(screen.queryByTestId("screen-error")).toBeNull();
  });
  it("the sidebar entry opens Settings, and a theme and a language change are sent to the service", async () => {
    const bridge = scriptedBridge();
    await mount(bridge);
    fireEvent.click(document.querySelector('.nav-item[data-screen-target="settings"]')!);
    expect(await screen.findByRole("heading", { level: 1, name: "Settings" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: "Light" }));
    fireEvent.click(screen.getByRole("radio", { name: "Türkçe" }));
    await waitFor(() => expect(bridge.calls.filter((c) => c.op === "set_settings").map((c) => c.params.patch)).toEqual([{ theme: "light" }, { language: "tr" }]));
    expect(await screen.findByRole("heading", { level: 1, name: "Ayarlar" })).toBeInTheDocument();
  });
});

describe("a failing screen never blanks the application", () => {
  function Boom(): never {
    throw new TypeError("x.slice is not a function");
  }
  it("shows the error in place, keeps the rest alive, and recovers when the screen changes", () => {
    const errors = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const onAction = vi.fn();
    const { rerender } = render(
      <div>
        <nav>stays</nav>
        <ScreenBoundary resetKey="settings" title="T" hint="H" action="Back" onAction={onAction}>
          <Boom />
        </ScreenBoundary>
      </div>,
    );
    expect(screen.getByTestId("screen-error")).toHaveTextContent("TypeError: x.slice is not a function");
    expect(screen.getByText("stays")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Back" }));
    expect(onAction).toHaveBeenCalledTimes(1);
    rerender(
      <div>
        <nav>stays</nav>
        <ScreenBoundary resetKey="overview" title="T" hint="H" action="Back" onAction={onAction}>
          <p>fine</p>
        </ScreenBoundary>
      </div>,
    );
    expect(screen.getByText("fine")).toBeInTheDocument();
    errors.mockRestore();
  });
});
