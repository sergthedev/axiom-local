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
  /** Video playback evidence (intro video): decoder counters and per-presented-frame timing, when available. */
  video: VideoReport | null;
}

export interface VideoReport {
  src_name: string;
  video_width: number;
  video_height: number;
  duration_s: number;
  current_time_s: number;
  total_video_frames: number | null;
  dropped_video_frames: number | null;
  corrupted_video_frames: number | null;
  presented_callbacks: number | null;
  presented_intervals: FrameStats | null;
  presented_media_span_s: number | null;
  rvfc_supported: boolean;
  /** [media time s, presentation time ms] of every presented frame callback (measurement runs only). */
  presented_timeline: [number, number][];
  /** Media element events with page time and media time: [name, performance.now() ms, currentTime s]. */
  events: [string, number, number][];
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
let videoEl: HTMLVideoElement | null = null;
let videoSnap: VideoReport | null = null;
const presented: { media: number; present: number }[] = [];
const events: [string, number, number][] = [];
const EVENT_NAMES = ["loadstart", "loadedmetadata", "loadeddata", "canplay", "canplaythrough", "playing", "waiting", "stalled", "suspend", "seeking", "seeked", "pause", "ended", "error", "emptied", "progress"];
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

/**
 * Measurement runs only: count the frames the video decoder presented. `requestVideoFrameCallback` reports one
 * callback per presented video frame (with the presentation time the page was told), which is closer to what the
 * viewer sees than rAF; `getVideoPlaybackQuality` adds the decoder's total and dropped counters. Both are
 * browser-reported proxies, not a capture of the display.
 */
export function attachVideoProbe(el: HTMLVideoElement): void {
  if (!active) return;
  videoEl = el;
  for (const name of EVENT_NAMES) {
    el.addEventListener(name, () => {
      if (events.length < 120) events.push([name, Math.round(performance.now() * 10) / 10, Math.round(el.currentTime * 1000) / 1000]);
    });
  }
  const rvfc = (el as HTMLVideoElement & { requestVideoFrameCallback?: (cb: (now: number, meta: { mediaTime: number; presentationTime: number }) => void) => number }).requestVideoFrameCallback;
  if (typeof rvfc !== "function") return;
  const tick = (_now: number, meta: { mediaTime: number; presentationTime: number }) => {
    presented.push({ media: meta.mediaTime, present: meta.presentationTime });
    if (!el.ended) rvfc.call(el, tick);
  };
  rvfc.call(el, tick);
}

/** Capture the decoder counters now (before the element is released); the report uses the last snapshot. */
export function snapshotVideo(): void {
  if (active && videoEl) videoSnap = videoReport(videoEl);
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
  const video = videoSnap ?? (videoEl ? videoReport(videoEl) : null);
  return {
    schema: "axiom.studio-perf/1",
    marks: { ...marks },
    intro_window: stats(inIntro),
    whole_run: stats(samples.map((s) => s.dt)),
    intro_intervals_ms: inIntro.map((x) => Math.round(x * 10) / 10),
    viewport: { width: window.innerWidth, height: window.innerHeight, dpr: window.devicePixelRatio },
    user_agent: navigator.userAgent,
    reduced_motion: window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    video,
  };
}

function videoReport(el: HTMLVideoElement): VideoReport {
  const q = (el as HTMLVideoElement & { getVideoPlaybackQuality?: () => VideoPlaybackQuality }).getVideoPlaybackQuality?.();
  const gaps: number[] = [];
  for (let i = 1; i < presented.length; i += 1) gaps.push(presented[i]!.present - presented[i - 1]!.present);
  const span = presented.length > 1 ? presented[presented.length - 1]!.media - presented[0]!.media : null;
  return {
    src_name: (el.currentSrc || el.src || "").split("/").pop() ?? "",
    video_width: el.videoWidth,
    video_height: el.videoHeight,
    duration_s: el.duration,
    current_time_s: el.currentTime,
    total_video_frames: q ? q.totalVideoFrames : null,
    dropped_video_frames: q ? q.droppedVideoFrames : null,
    corrupted_video_frames: q ? q.corruptedVideoFrames : null,
    presented_callbacks: presented.length || null,
    presented_intervals: stats(gaps),
    presented_media_span_s: span,
    presented_timeline: presented.map((p) => [Math.round(p.media * 1000) / 1000, Math.round(p.present * 10) / 10] as [number, number]),
    events: [...events],
    rvfc_supported: typeof (el as unknown as { requestVideoFrameCallback?: unknown }).requestVideoFrameCallback === "function",
  };
}
