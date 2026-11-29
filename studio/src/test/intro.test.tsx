import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MARK } from "../brand/geometry";
import { Intro, INTRO_SETTLED_MS } from "../intro/Intro";
import { layoutDabs, SWEEP } from "../intro/path";
import { readFileSync } from "node:fs";
import path from "node:path";

const root = path.resolve(__dirname, "..");
const introCss = readFileSync(path.join(root, "styles", "intro.css"), "utf8");
const introSource = readFileSync(path.join(root, "intro", "Intro.tsx"), "utf8");

/** Bodies of every @keyframes rule, by brace matching. */
function keyframeBlocks(css: string): string[] {
  const out: string[] = [];
  for (const m of css.matchAll(/@keyframes\s+[\w-]+\s*\{/g)) {
    let depth = 1;
    let i = m.index! + m[0].length;
    const start = i;
    while (depth > 0 && i < css.length) {
      if (css[i] === "{") depth += 1;
      else if (css[i] === "}") depth -= 1;
      i += 1;
    }
    out.push(css.slice(start, i - 1));
  }
  return out;
}

function mockMotion(reduced: boolean) {
  vi.stubGlobal("matchMedia", (q: string) => ({ matches: reduced && q.includes("reduce"), media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false }));
}
beforeEach(() => vi.useFakeTimers());
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

describe("signature intro", () => {
  it("plays once for about two seconds and then hands over, without any loading text", () => {
    mockMotion(false);
    const done = vi.fn();
    render(<Intro onDone={done} />);
    const intro = screen.getByTestId("intro");
    expect(intro.textContent).toBe("AXIOM"); // the wordmark only: no progress, no status text
    expect(intro.querySelector("progress,[role=progressbar]")).toBeNull();
    act(() => vi.advanceTimersByTime(1900));
    expect(intro.className).toContain("leaving");
    expect(done).not.toHaveBeenCalled();
    act(() => vi.advanceTimersByTime(500));
    expect(done).toHaveBeenCalledTimes(1);
  });
  it("can be skipped by any key or click, so it never traps the person", () => {
    mockMotion(false);
    const done = vi.fn();
    render(<Intro onDone={done} />);
    fireEvent.keyDown(window, { key: "x" });
    act(() => vi.advanceTimersByTime(250));
    expect(done).toHaveBeenCalledTimes(1);
    act(() => vi.advanceTimersByTime(3000));
    expect(done).toHaveBeenCalledTimes(1);
  });
  it("respects reduced motion by showing the final frame briefly", () => {
    mockMotion(true);
    const done = vi.fn();
    render(<Intro onDone={done} />);
    act(() => vi.advanceTimersByTime(850));
    expect(done).toHaveBeenCalledTimes(1);
  });
  it("is hidden from assistive technology", () => {
    mockMotion(false);
    render(<Intro onDone={() => undefined} />);
    expect(screen.getByTestId("intro")).toHaveAttribute("aria-hidden", "true");
  });
});

describe("intro performance contract (STUDIO-002)", () => {
  it("animates only opacity and transform, with no blur, filter, blend, stroke or layout animation", () => {
    const css = introCss.replace(/\/\*[\s\S]*?\*\//g, "");
    const frames = keyframeBlocks(css);
    expect(frames.length).toBeGreaterThanOrEqual(6);
    for (const block of frames) {
      const props = [...block.matchAll(/([a-z-]+)\s*:/g)].map((m) => m[1]!);
      for (const p of props) expect(["opacity", "transform"], `${p} in ${block.slice(0, 40)}`).toContain(p);
    }
    expect(css).not.toMatch(/mix-blend-mode|backdrop-filter|feGaussianBlur|stroke-dash/);
    expect(introSource.replace(/\/\*[\s\S]*?\*\//g, "").replace(/\/\/.*$/gm, "")).not.toMatch(/feGaussianBlur|stroke-?[dD]ash|filter=\{`url\(#[wms]/);
  });
  it("places every light element on the real curve and keeps the canonical mark paths", () => {
    const dabs = layoutDabs();
    expect(dabs.length).toBeGreaterThan(40);
    expect(dabs.length).toBeLessThan(120); // bounded layer count
    for (const d of dabs) {
      expect(d.delayMs).toBeGreaterThanOrEqual(SWEEP.startMs - SWEEP.leadMs - 1);
      expect(d.delayMs).toBeLessThanOrEqual(SWEEP.startMs + SWEEP.durationMs);
    }
    // monotone along the curve: later dabs light up later within each kind
    for (const kind of ["core", "glow", "haze"] as const) {
      const ds = dabs.filter((d) => d.kind === kind).map((d) => d.delayMs);
      expect([...ds].sort((a, b) => a - b)).toEqual(ds);
    }
    expect(MARK.pieces).toHaveLength(2);
  });
  it("renders the two pieces as separate static layers with exactly the canonical geometry", () => {
    mockMotion(false);
    render(<Intro onDone={() => undefined} />);
    const pieces = screen.getByTestId("intro").querySelectorAll("svg.piece");
    expect(pieces).toHaveLength(2);
    const d = [...pieces].map((p) => p.querySelector("path")!.getAttribute("d"));
    expect(d).toEqual([...MARK.pieces]);
  });
  it("does not mount the workspace before the mark has landed, then asks for it exactly once", () => {
    mockMotion(false);
    const settled = vi.fn();
    render(<Intro onDone={() => undefined} onSettled={settled} />);
    act(() => vi.advanceTimersByTime(INTRO_SETTLED_MS - 10));
    expect(settled).not.toHaveBeenCalled();
    act(() => vi.advanceTimersByTime(20));
    expect(settled).toHaveBeenCalledTimes(1);
  });
  it("removes its listeners and timers when unmounted early", () => {
    mockMotion(false);
    const done = vi.fn();
    const { unmount } = render(<Intro onDone={done} />);
    unmount();
    act(() => vi.advanceTimersByTime(5000));
    fireEvent.keyDown(window, { key: "x" });
    expect(done).not.toHaveBeenCalled();
  });
});
