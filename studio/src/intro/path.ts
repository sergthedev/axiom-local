/**
 * Geometry and timing helpers for the intro light sweep (STUDIO-002).
 *
 * The sweep follows one cubic Bezier curve in a fixed 1600 x 900 design space. Every moving or fading
 * element is placed from this curve once, at mount, as plain HTML boxes that are animated with
 * compositor-friendly properties only (transform, opacity). No blur filter, stroke animation or
 * layout-affecting property is used while it plays.
 */

export const STAGE = { width: 1600, height: 900 } as const;

type Pt = readonly [number, number];
export const ARC: readonly [Pt, Pt, Pt, Pt] = [
  [-160, 760],
  [420, 700],
  [980, 380],
  [1760, 40],
];

/** CSS `cubic-bezier(0.42, 0.06, 0.28, 1)`: the easing of the head's travel. */
const EASE: readonly [number, number, number, number] = [0.42, 0.06, 0.28, 1];

function bez(t: number, a: number, b: number, c: number, d: number): number {
  const u = 1 - t;
  return u * u * u * a + 3 * u * u * t * b + 3 * u * t * t * c + t * t * t * d;
}

export function pointOnArc(t: number): { x: number; y: number; angle: number } {
  const [p0, p1, p2, p3] = ARC;
  const x = bez(t, p0[0], p1[0], p2[0], p3[0]);
  const y = bez(t, p0[1], p1[1], p2[1], p3[1]);
  const e = 1e-3;
  const x2 = bez(Math.min(1, t + e), p0[0], p1[0], p2[0], p3[0]);
  const y2 = bez(Math.min(1, t + e), p0[1], p1[1], p2[1], p3[1]);
  const x1 = bez(Math.max(0, t - e), p0[0], p1[0], p2[0], p3[0]);
  const y1 = bez(Math.max(0, t - e), p0[1], p1[1], p2[1], p3[1]);
  return { x, y, angle: (Math.atan2(y2 - y1, x2 - x1) * 180) / Math.PI };
}

/** Table of cumulative arc length so that positions can be asked for by fraction of length. */
const SAMPLES = 400;
const table: number[] = (() => {
  const out = [0];
  let prev = pointOnArc(0);
  for (let i = 1; i <= SAMPLES; i += 1) {
    const p = pointOnArc(i / SAMPLES);
    out.push(out[i - 1]! + Math.hypot(p.x - prev.x, p.y - prev.y));
    prev = p;
  }
  return out;
})();
export const ARC_LENGTH = table[SAMPLES]!;

/** Point at fraction `f` (0..1) of the curve's length. */
export function atLength(f: number): { x: number; y: number; angle: number } {
  const target = Math.min(1, Math.max(0, f)) * ARC_LENGTH;
  let lo = 0;
  let hi = SAMPLES;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (table[mid]! <= target) lo = mid;
    else hi = mid;
  }
  const span = table[hi]! - table[lo]!;
  const t = (lo + (span === 0 ? 0 : (target - table[lo]!) / span)) / SAMPLES;
  return pointOnArc(t);
}

/** Progress (0..1) of the head after normalized time `x` (0..1) under the intro easing. */
export function easeProgress(x: number): number {
  const [x1, y1, x2, y2] = EASE;
  let lo = 0;
  let hi = 1;
  let t = x;
  for (let i = 0; i < 40; i += 1) {
    t = (lo + hi) / 2;
    const cx = bez(t, 0, x1, x2, 1);
    if (cx < x) lo = t;
    else hi = t;
  }
  return bez(t, 0, y1, y2, 1);
}

/** Normalized time at which the head has covered fraction `p` of the curve (inverse of easeProgress). */
export function timeForProgress(p: number): number {
  let lo = 0;
  let hi = 1;
  for (let i = 0; i < 40; i += 1) {
    const mid = (lo + hi) / 2;
    if (easeProgress(mid) < p) lo = mid;
    else hi = mid;
  }
  return (lo + hi) / 2;
}

export interface DabSpec {
  kind: "core" | "glow" | "haze";
  x: number;
  y: number;
  angle: number;
  width: number;
  height: number;
  /** Animation delay in ms from intro start, such that the dab lights up as the head passes. */
  delayMs: number;
  /** Peak and resting opacity (the trail settles quietly after the head has passed). */
  peak: number;
  rest: number;
}

export const SWEEP = { startMs: 150, durationMs: 700, leadMs: 40 } as const;

const KINDS = [
  { kind: "core", spacing: 46, width: 190, height: 12, peak: 0.9, rest: 0.34 },
  { kind: "glow", spacing: 110, width: 300, height: 44, peak: 0.34, rest: 0.13 },
  { kind: "haze", spacing: 230, width: 560, height: 170, peak: 0.14, rest: 0.055 },
] as const;

function smooth(a: number, b: number, x: number): number {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
}

/** Brightness along the curve: nothing at the far ends, brightest in the upper right. */
export function profile(f: number): number {
  return (0.5 + 0.5 * smooth(0.25, 0.85, f)) * smooth(0.02, 0.14, f) * (1 - smooth(0.9, 1, f));
}

export function layoutDabs(): DabSpec[] {
  const out: DabSpec[] = [];
  for (const k of KINDS) {
    const n = Math.max(2, Math.round(ARC_LENGTH / k.spacing));
    for (let i = 0; i < n; i += 1) {
      const f = (i + 0.5) / n;
      const p = atLength(f);
      const g = profile(f);
      if (g < 0.02) continue;
      out.push({
        kind: k.kind,
        x: p.x,
        y: p.y,
        angle: p.angle,
        width: k.width,
        height: k.height,
        delayMs: Math.round(SWEEP.startMs + SWEEP.durationMs * timeForProgress(f) - SWEEP.leadMs),
        peak: Math.round(k.peak * g * 1000) / 1000,
        rest: Math.round(k.rest * g * 1000) / 1000,
      });
    }
  }
  return out;
}

/** WAAPI keyframes for the travelling head: translate and rotate along the curve, nothing else. */
export function headKeyframes(steps = 48): Keyframe[] {
  const frames: Keyframe[] = [];
  for (let i = 0; i <= steps; i += 1) {
    const x = i / steps;
    const p = atLength(easeProgress(x));
    frames.push({
      offset: x,
      transform: `translate3d(${p.x.toFixed(1)}px, ${p.y.toFixed(1)}px, 0) rotate(${p.angle.toFixed(2)}deg)`,
      opacity: x < 0.04 ? x / 0.04 : x > 0.88 ? Math.max(0, (1 - x) / 0.12) : 1,
    });
  }
  return frames;
}
