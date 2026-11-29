/**
 * Frame-timing probe (STUDIO-002, checkpoint A).
 *
 * Records `requestAnimationFrame` intervals from page start and named marks, then reports them to the
 * desktop shell, which writes a JSON file only when the person started the app with
 * `AXIOM_STUDIO_PERF_OUT=<file>` (a measurement run). Without that variable the probe is never started and
 * nothing is recorded or sent. rAF intervals are a frame-scheduling proxy: they do not prove what the
 * display presented. Nothing here leaves the machine.
 */

export interface FrameStats {
  frames: number;
  mean_ms: number;
  median_ms: number;
  p95_ms: number;
  p99_ms: number;
  max_ms: number;
  over_20_ms: number;
  over_33_ms: number;
  over_50_ms: number;
}

export interface PerfReport {
  schema: "axiom.studio-perf/1";
  marks: Record<string, number>;
  intro_window: FrameStats | null;
  whole_run: FrameStats | null;
  intro_intervals_ms: number[];
  viewport: { width: number; height: number; dpr: number };
  user_agent: string;
  reduced_motion: boolean;
}

export function stats(intervals: number[]): FrameStats | null {
  if (intervals.length === 0) return null;
  const sorted = [...intervals].sort((a, b) => a - b);
  const q = (p: number) => sorted[Math.min(sorted.length - 1, Math.ceil(p * sorted.length) - 1)]!;
  const round = (x: number) => Math.round(x * 100) / 100;
  return {
    frames: sorted.length,
    mean_ms: round(sorted.reduce((a, b) => a + b, 0) / sorted.length),
    median_ms: round(q(0.5)),
    p95_ms: round(q(0.95)),
    p99_ms: round(q(0.99)),
    max_ms: round(sorted[sorted.length - 1]!),
    over_20_ms: sorted.filter((x) => x > 20).length,
    over_33_ms: sorted.filter((x) => x > 33.4).length,
    over_50_ms: sorted.filter((x) => x > 50).length,
  };
}

let active = false;
let last: number | null = null;
const samples: { t: number; dt: number }[] = [];
const marks: Record<string, number> = {};
let raf = 0;

export function probeActive(): boolean {
  return active;
}

export function mark(name: string): void {
  if (active && !(name in marks)) marks[name] = Math.round(performance.now() * 100) / 100;
}

export function startProbe(): void {
  if (active) return;
  active = true;
  const tick = (now: number) => {
    if (last !== null) samples.push({ t: now, dt: now - last });
    last = now;
    raf = window.requestAnimationFrame(tick);
  };
  raf = window.requestAnimationFrame(tick);
}

export function buildReport(): PerfReport {
  window.cancelAnimationFrame(raf);
  active = false;
  const from = marks["intro_start"];
  const to = marks["intro_done"];
  const inIntro =
    from !== undefined && to !== undefined ? samples.filter((s) => s.t >= from && s.t <= to).map((s) => s.dt) : [];
  return {
    schema: "axiom.studio-perf/1",
    marks: { ...marks },
    intro_window: stats(inIntro),
    whole_run: stats(samples.map((s) => s.dt)),
    intro_intervals_ms: inIntro.map((x) => Math.round(x * 10) / 10),
    viewport: { width: window.innerWidth, height: window.innerHeight, dpr: window.devicePixelRatio },
    user_agent: navigator.userAgent,
    reduced_motion: window.matchMedia("(prefers-reduced-motion: reduce)").matches,
  };
}
