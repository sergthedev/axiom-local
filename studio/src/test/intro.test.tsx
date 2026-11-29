import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Intro } from "../intro/Intro";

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
