import { readFileSync, statSync } from "node:fs";
import path from "node:path";
import { createHash } from "node:crypto";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MARK } from "../brand/geometry";
import { releaseIntroVideo } from "../intro/preload";
import { END_SLACK_MS, INTRO_FADE_MS, INTRO_LEAVE_MS, INTRO_SETTLED_S, Intro, START_WATCHDOG_MS } from "../intro/Intro";

const root = path.resolve(__dirname, "..", "..");
const repo = path.resolve(root, "..");

function mockMotion(reduced: boolean) {
  vi.stubGlobal("matchMedia", (q: string) => ({ matches: reduced && q.includes("reduce"), media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false }));
}

let fetchMock: ReturnType<typeof vi.fn>;
let play: ReturnType<typeof vi.fn>;
let pause: ReturnType<typeof vi.fn>;
let load: ReturnType<typeof vi.fn>;
beforeEach(() => {
  vi.useFakeTimers();
  play = vi.fn(() => Promise.resolve());
  pause = vi.fn();
  load = vi.fn();
  releaseIntroVideo();
  fetchMock = vi.fn(() => Promise.resolve({ ok: true, status: 200, blob: () => Promise.resolve(new Blob(["x"])) }));
  vi.stubGlobal("fetch", fetchMock);
  URL.createObjectURL = vi.fn(() => "blob:local-intro");
  URL.revokeObjectURL = vi.fn();
  Object.defineProperty(HTMLMediaElement.prototype, "play", { configurable: true, value: play });
  Object.defineProperty(HTMLMediaElement.prototype, "pause", { configurable: true, value: pause });
  Object.defineProperty(HTMLMediaElement.prototype, "load", { configurable: true, value: load });
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

/** Let the preload (fetch -> blob -> src -> play) settle under fake timers. */
async function flush() {
  await act(async () => {
    for (let i = 0; i < 6; i += 1) await Promise.resolve();
  });
}
const videoOf = () => screen.getByTestId("intro").querySelector("video") as HTMLVideoElement;
const still = () => screen.getByTestId("intro").querySelector("img.intro-still") as HTMLImageElement;

describe("pre-rendered signature intro", () => {
  it("is one local, muted, inline, non-looping, control-free video with a poster, hidden from assistive technology", async () => {
    mockMotion(false);
    render(<Intro onDone={() => undefined} />);
    await flush();
    const v = videoOf();
    expect(v.muted).toBe(true);
    expect(v.hasAttribute("loop")).toBe(false);
    expect(v.hasAttribute("controls")).toBe(false);
    expect(v.getAttribute("playsinline")).not.toBeNull();
    expect(v.getAttribute("src")).toBe("blob:local-intro"); // the bundled file, read once, played from memory
    expect(String(fetchMock.mock.calls[0]![0])).toMatch(/intro-2880x1440-60fps.*\.mp4$/);
    expect(String(fetchMock.mock.calls[0]![0])).not.toMatch(/^https?:/);
    expect(v.getAttribute("poster")).toMatch(/intro-first/);
    expect(screen.getByTestId("intro")).toHaveAttribute("aria-hidden", "true");
    expect(screen.getByTestId("intro").textContent).toBe(""); // no loading text, progress or status
    expect(play).toHaveBeenCalledTimes(1);
  });

  it("plays once: at the end it fades out, hands over exactly once, and never replays", async () => {
    mockMotion(false);
    const done = vi.fn();
    render(<Intro onDone={done} />);
    await flush();
    const v = videoOf();
    act(() => { v.dispatchEvent(new Event("playing")); });
    act(() => { v.dispatchEvent(new Event("ended")); });
    expect(screen.getByTestId("intro").className).toContain("leaving");
    expect(done).not.toHaveBeenCalled();
    act(() => vi.advanceTimersByTime(INTRO_FADE_MS + 10));
    act(() => vi.advanceTimersByTime(60000));
    expect(done).toHaveBeenCalledTimes(1);
    expect(play).toHaveBeenCalledTimes(1);
  });

  it("asks for the workspace only once the 3.05 s choreography has finished (during the hold)", () => {
    mockMotion(false);
    const settled = vi.fn();
    render(<Intro onDone={() => undefined} onSettled={settled} />);
    const v = videoOf();
    act(() => { v.dispatchEvent(new Event("playing")); });
    Object.defineProperty(v, "currentTime", { configurable: true, value: INTRO_SETTLED_S - 0.2 });
    act(() => { v.dispatchEvent(new Event("timeupdate")); });
    expect(settled).not.toHaveBeenCalled();
    Object.defineProperty(v, "currentTime", { configurable: true, value: INTRO_SETTLED_S + 0.05 });
    act(() => { v.dispatchEvent(new Event("timeupdate")); });
    act(() => { v.dispatchEvent(new Event("timeupdate")); });
    expect(settled).toHaveBeenCalledTimes(1);
  });

  it("a video that fails to load shows the matching final still and continues into the app (bounded)", () => {
    mockMotion(false);
    const done = vi.fn();
    render(<Intro onDone={done} />);
    act(() => { videoOf().dispatchEvent(new Event("error")); });
    expect(still().className).toContain("on");
    act(() => vi.advanceTimersByTime(INTRO_FADE_MS + 300));
    expect(done).toHaveBeenCalledTimes(1);
  });

  it("a video that never starts is cut off by the watchdog, one that never ends too", () => {
    mockMotion(false);
    const a = vi.fn();
    render(<Intro onDone={a} />);
    act(() => vi.advanceTimersByTime(START_WATCHDOG_MS + 100));
    expect(still().className).toContain("on");
    act(() => vi.advanceTimersByTime(INTRO_FADE_MS + 400));
    expect(a).toHaveBeenCalledTimes(1);
    cleanup();
    const b = vi.fn();
    render(<Intro onDone={b} />);
    act(() => { videoOf().dispatchEvent(new Event("playing")); });
    act(() => vi.advanceTimersByTime(START_WATCHDOG_MS + INTRO_LEAVE_MS + END_SLACK_MS + 100));
    expect(still().className).toContain("on");
    act(() => vi.advanceTimersByTime(INTRO_FADE_MS + 400));
    expect(b).toHaveBeenCalledTimes(1);
  });

  it("a rejected play() (autoplay refused) falls back to the still and continues", async () => {
    mockMotion(false);
    play.mockImplementation(() => Promise.reject(new Error("NotAllowedError")));
    const done = vi.fn();
    render(<Intro onDone={done} />);
    await act(async () => { await Promise.resolve(); });
    expect(still().className).toContain("on");
    act(() => vi.advanceTimersByTime(INTRO_FADE_MS + 400));
    expect(done).toHaveBeenCalledTimes(1);
  });

  it("any key or click skips it, pauses the video and hands over once", () => {
    mockMotion(false);
    const done = vi.fn();
    const settled = vi.fn();
    render(<Intro onDone={done} onSettled={settled} />);
    fireEvent.keyDown(window, { key: "x" });
    expect(pause).toHaveBeenCalled();
    act(() => vi.advanceTimersByTime(250));
    expect(done).toHaveBeenCalledTimes(1);
    expect(settled).toHaveBeenCalledTimes(1);
    act(() => vi.advanceTimersByTime(60000));
    expect(done).toHaveBeenCalledTimes(1);
  });

  it("reduced motion never plays the video: the exact final composition, then a quick hand-off", () => {
    mockMotion(true);
    const done = vi.fn();
    render(<Intro onDone={done} />);
    expect(play).not.toHaveBeenCalled();
    expect(still().className).toContain("on");
    act(() => vi.advanceTimersByTime(800));
    expect(done).toHaveBeenCalledTimes(1);
  });

  it("releases listeners, timers and the decoder on unmount and never calls onDone afterwards", () => {
    mockMotion(false);
    const done = vi.fn();
    const add = vi.spyOn(window, "addEventListener");
    const remove = vi.spyOn(window, "removeEventListener");
    const { unmount } = render(<Intro onDone={done} />);
    const added = add.mock.calls.filter(([t]) => t === "keydown" || t === "pointerdown").length;
    const v = videoOf();
    unmount();
    expect(remove.mock.calls.filter(([t]) => t === "keydown" || t === "pointerdown").length).toBe(added);
    expect(v.getAttribute("src")).toBeNull();
    expect(load).toHaveBeenCalled();
    act(() => vi.advanceTimersByTime(60000));
    expect(done).not.toHaveBeenCalled();
    expect(vi.getTimerCount()).toBe(0);
  });
});

describe("the shipped asset is the rendered approved reference (STUDIO-002 intro hotfix)", () => {
  const manifest = JSON.parse(readFileSync(path.join(root, "intro-source", "MANIFEST.json"), "utf8"));
  const sha = (file: string) => createHash("sha256").update(readFileSync(file)).digest("hex");

  it("the manifest matches the reference source, the video and both stills byte for byte", () => {
    const assets = path.join(root, "src", "intro", "assets");
    expect(sha(path.join(repo, "docs", "studio", "intro-reference.html"))).toBe(manifest.reference.sha256);
    expect(sha(path.join(assets, manifest.asset.file))).toBe(manifest.asset.sha256);
    expect(statSync(path.join(assets, manifest.asset.file)).size).toBe(manifest.asset.bytes);
    expect(sha(path.join(assets, "intro-first.png"))).toBe(manifest.asset.first_frame_sha256);
    expect(sha(path.join(assets, "intro-final.png"))).toBe(manifest.asset.final_frame_sha256);
  });
  it("is a 60 fps, 2:1, Retina-resolution, 3.4 s render of the 3.05 s choreography plus a short hold", () => {
    expect(manifest.render.fps).toBe(60);
    expect(manifest.render.size_px).toEqual([2880, 1440]);
    expect(manifest.asset.frames).toBe(204);
    expect(manifest.asset.duration_s).toBe(3.4);
    expect(manifest.fidelity_decoded_vs_render.frames_decoded).toBe(204);
    expect(manifest.fidelity_decoded_vs_render.psnr_min_db).toBeGreaterThan(45);
    expect(INTRO_SETTLED_S).toBe(3.05);
  });
  it("the approved source holds the canonical mark paths, the wordmark and the slogan", () => {
    const ref = readFileSync(path.join(repo, "docs", "studio", "intro-reference.html"), "utf8");
    expect([...ref.matchAll(/<path d="(M\d[^"]*Z)"/g)].map((m) => m[1])).toEqual([...MARK.pieces]);
    expect(ref).toContain(">AXIOM<");
    expect(ref).toContain("PRECISION OVER PROBABILITY.");
    expect(ref).toContain("M-70 490 Q230 5 900 -12");
  });
  it("the page animates nothing while the video plays: the stylesheet has no animation, filter or blend", () => {
    const css = readFileSync(path.join(root, "src", "styles", "intro.css"), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
    expect(css).not.toMatch(/@keyframes|animation\s*:|filter\s*:|mix-blend-mode|backdrop-filter/);
  });
});
