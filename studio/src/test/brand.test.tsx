import { act, cleanup, render, screen } from "@testing-library/react";
import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Intro, INTRO_DONE_MS } from "../intro/Intro";
import { MARK, parseMark } from "../brand/geometry";
import { Mark } from "../components/Mark";

/** The recovered original geometry (docs/studio/DESIGN_LOCK.md). The path data is the lock. */
const LOWER = "M3 88L30 88L53 48L39 26Z";
const UPPER = "M44 21L57 0L109 88L82 88Z";
const VIEWBOX = "0 0 112 88";
const brand = path.resolve(__dirname, "..", "brand");

afterEach(cleanup);

describe("canonical mark geometry", () => {
  it("is exactly the recovered path data and viewBox", () => {
    expect(MARK.pieces).toEqual([LOWER, UPPER]);
    expect(MARK.viewBox).toBe(VIEWBOX);
  });
  it("every checked-in brand SVG carries the same two paths (no drift)", () => {
    for (const file of readdirSync(brand).filter((f) => f.endsWith(".svg"))) {
      const svg = readFileSync(path.join(brand, file), "utf8");
      // the titanium finish repeats each path for its shading layers; the unique geometry is still two paths
      const unique = new Set([...svg.matchAll(/<path\s+d="([^"]+)"/g)].map((m) => m[1]));
      expect(unique, file).toEqual(new Set([LOWER, UPPER]));
      expect(/viewBox="([^"]+)"/.exec(svg)?.[1], file).toBe(VIEWBOX);
      if (file === "axiom-mark.svg") expect(parseMark(svg).pieces).toEqual([LOWER, UPPER]);
    }
  });
  it("no source file keeps the rejected polygons or an independent copy of the paths", () => {
    const src = path.resolve(__dirname, "..");
    const walk = (dir: string): string[] => readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(path.join(dir, e.name)) : [path.join(dir, e.name)]));
    for (const file of walk(src).filter((f) => /\.(tsx?|css)$/.test(f) && !f.endsWith("brand.test.tsx"))) {
      const text = readFileSync(file, "utf8");
      expect(text, file).not.toContain("512,170");
      expect(text, file).not.toContain("M3 88L30 88");
    }
  });
  it("Mark renders the locked paths in both finishes", () => {
    for (const variant of ["flat", "titanium"] as const) {
      const { container, unmount } = render(<Mark variant={variant} size={64} />);
      const ds = [...container.querySelectorAll("path")].map((p) => p.getAttribute("d"));
      expect(new Set(ds)).toEqual(new Set([LOWER, UPPER]));
      expect(container.querySelector("svg")?.getAttribute("viewBox")).toBe(VIEWBOX);
      unmount();
    }
  });
  it("is scaled uniformly (aspect ratio of the locked viewBox is kept)", () => {
    const { container } = render(<Mark size={112} />);
    const svg = container.querySelector("svg")!;
    expect(Number(svg.getAttribute("width")) / Number(svg.getAttribute("height"))).toBeCloseTo(112 / 88, 6);
  });
});

function mockMotion(reduced: boolean) {
  vi.stubGlobal("matchMedia", (q: string) => ({ matches: reduced && q.includes("reduce"), media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false }));
}

describe("intro: locked geometry, one shot, clean unmount", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

  it("assembles exactly the locked paths (two separate pieces) and then the wordmark", () => {
    mockMotion(false);
    render(<Intro onDone={() => undefined} />);
    const root = screen.getByTestId("intro");
    const lower = root.querySelector(".piece-lower path")!.getAttribute("d");
    const upper = root.querySelector(".piece-upper path")!.getAttribute("d");
    expect([lower, upper]).toEqual([LOWER, UPPER]);
    expect(root.querySelectorAll(".piece")).toHaveLength(2);
    expect(root.querySelector(".intro-word")?.textContent).toBe("AXIOM");
    expect(root.querySelector("progress,[role=progressbar]")).toBeNull();
  });
  it("calls onDone exactly once after the ~2 s timeline", () => {
    mockMotion(false);
    const done = vi.fn();
    render(<Intro onDone={done} />);
    act(() => vi.advanceTimersByTime(INTRO_DONE_MS - 50));
    expect(done).not.toHaveBeenCalled();
    act(() => vi.advanceTimersByTime(100));
    act(() => vi.advanceTimersByTime(5000));
    expect(done).toHaveBeenCalledTimes(1);
  });
  it("leaves no timer or listener behind after unmount, and never calls onDone afterwards", () => {
    mockMotion(false);
    const done = vi.fn();
    const add = vi.spyOn(window, "addEventListener");
    const remove = vi.spyOn(window, "removeEventListener");
    const { unmount } = render(<Intro onDone={done} />);
    const added = add.mock.calls.filter(([t]) => t === "keydown" || t === "pointerdown").length;
    unmount();
    expect(remove.mock.calls.filter(([t]) => t === "keydown" || t === "pointerdown").length).toBe(added);
    act(() => vi.advanceTimersByTime(10000));
    expect(done).not.toHaveBeenCalled();
    expect(vi.getTimerCount()).toBe(0);
  });
  it("reduced motion: static final composition, quick hand-off", () => {
    mockMotion(true);
    const done = vi.fn();
    render(<Intro onDone={done} />);
    act(() => vi.advanceTimersByTime(800));
    expect(done).toHaveBeenCalledTimes(1);
  });
});
