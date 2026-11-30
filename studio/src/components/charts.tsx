import { useMemo } from "react";
import type { Stats } from "../bridge/types";
import { useStudio } from "../state/studio";
import { formatNumber } from "../lib/format";

/** Round-number ticks for [min, max]. Display only. */
export function niceTicks(min: number, max: number, count = 5): number[] {
  if (!Number.isFinite(min) || !Number.isFinite(max)) return [];
  if (min === max) return [min];
  const span = max - min;
  const rough = span / Math.max(1, count);
  const pow = 10 ** Math.floor(Math.log10(rough));
  const err = rough / pow;
  const step = (err >= 7.5 ? 10 : err >= 3.5 ? 5 : err >= 1.5 ? 2 : 1) * pow;
  const first = Math.ceil(min / step) * step;
  const ticks: number[] = [];
  for (let v = first; v <= max + step * 1e-9; v += step) ticks.push(Number(v.toPrecision(12)));
  return ticks;
}

function extent(values: number[]): [number, number] {
  let lo = Infinity;
  let hi = -Infinity;
  for (const v of values) {
    if (v < lo) lo = v;
    if (v > hi) hi = v;
  }
  if (lo === hi) return [lo - 1, hi + 1];
  const pad = (hi - lo) * 0.04;
  return [lo - pad, hi + pad];
}

const W = 640;
const H = 340;
const M = { l: 58, r: 16, t: 14, b: 40 };

const SHAPES = ["circle", "square", "triangle", "diamond", "cross", "plus", "ring", "star"] as const;
function Marker({ shape, x, y, r, fill, opacity = 0.8 }: { shape: (typeof SHAPES)[number]; x: number; y: number; r: number; fill: string; opacity?: number }) {
  const common = { fill, fillOpacity: opacity, stroke: "var(--surface)", strokeWidth: 0.6 };
  switch (shape) {
    case "square":
      return <rect x={x - r} y={y - r} width={2 * r} height={2 * r} rx={1} {...common} />;
    case "triangle":
      return <polygon points={`${x},${y - r * 1.15} ${x + r * 1.1},${y + r * 0.9} ${x - r * 1.1},${y + r * 0.9}`} {...common} />;
    case "diamond":
      return <polygon points={`${x},${y - r * 1.2} ${x + r * 1.2},${y} ${x},${y + r * 1.2} ${x - r * 1.2},${y}`} {...common} />;
    case "cross":
      return <path d={`M${x - r},${y - r} L${x + r},${y + r} M${x - r},${y + r} L${x + r},${y - r}`} stroke={fill} strokeWidth={1.6} fill="none" opacity={opacity} />;
    case "plus":
      return <path d={`M${x - r * 1.1},${y} L${x + r * 1.1},${y} M${x},${y - r * 1.1} L${x},${y + r * 1.1}`} stroke={fill} strokeWidth={1.6} fill="none" opacity={opacity} />;
    case "ring":
      return <circle cx={x} cy={y} r={r} fill="none" stroke={fill} strokeWidth={1.5} opacity={opacity} />;
    case "star":
      return <polygon points={`${x},${y - r * 1.3} ${x + r * 0.4},${y - r * 0.4} ${x + r * 1.3},${y - r * 0.3} ${x + r * 0.6},${y + r * 0.35} ${x + r * 0.8},${y + r * 1.2} ${x},${y + r * 0.7} ${x - r * 0.8},${y + r * 1.2} ${x - r * 0.6},${y + r * 0.35} ${x - r * 1.3},${y - r * 0.3} ${x - r * 0.4},${y - r * 0.4}`} {...common} />;
    default:
      return <circle cx={x} cy={y} r={r} {...common} />;
  }
}

export function seriesColor(i: number): string {
  return `var(--series-${(i % 8) + 1})`;
}

export type AxisScale = "linear" | "log10";

/** Ticks for a base-10 logarithmic axis over [lo, hi] (both > 0): powers of ten, or 1-2-5 steps inside a single decade. */
export function logTicks(lo: number, hi: number): number[] {
  if (!(lo > 0) || !(hi >= lo) || !Number.isFinite(hi)) return [];
  const a = Math.floor(Math.log10(lo));
  const b = Math.ceil(Math.log10(hi));
  if (b - a <= 1) {
    const out: number[] = [];
    for (let d = a; d <= b; d++) for (const m of [1, 2, 5]) {
      const v = Number(`${m}e${d}`);
      if (v >= lo * (1 - 1e-12) && v <= hi * (1 + 1e-12)) out.push(v);
    }
    return out.length ? out : [lo, hi];
  }
  const step = Math.max(1, Math.ceil((b - a) / 7));
  const out: number[] = [];
  for (let d = a; d <= b; d += step) out.push(Number(`1e${d}`));
  return out.filter((v) => v >= lo * (1 - 1e-12) && v <= hi * (1 + 1e-12));
}

/** A log axis is used only when every represented value is finite and strictly positive; otherwise the axis stays linear (no point is ever dropped or adjusted). */
function effectiveScale(scale: AxisScale | undefined, values: number[]): AxisScale {
  return scale === "log10" && values.length > 0 && values.every((v) => Number.isFinite(v) && v > 0) ? "log10" : "linear";
}

interface ScatterProps {
  xLabel: string;
  yLabel: string;
  points: { x: number; y: number; group?: number }[];
  centers?: { x: number; y: number; group: number }[];
  ariaLabel: string;
  /** Display scale of each axis. The data, the result and the clustering are always in original units. */
  xScale?: AxisScale;
  yScale?: AxisScale;
  /** Text added to an axis label when that axis is logarithmic (for example "log₁₀ scale"). */
  logSuffix?: string;
}

export function ScatterPlot({ xLabel, yLabel, points, centers, ariaLabel, xScale, yScale, logSuffix = "log₁₀" }: ScatterProps) {
  const { state } = useStudio();
  const lang = state.settings.language;
  const grouped = points.some((p) => p.group !== undefined);
  const { sx, sy, xt, yt, xs, ys } = useMemo(() => {
    const xv = points.map((p) => p.x).concat((centers ?? []).map((c) => c.x));
    const yv = points.map((p) => p.y).concat((centers ?? []).map((c) => c.y));
    const xs = effectiveScale(xScale, xv);
    const ys = effectiveScale(yScale, yv);
    const tx = (v: number) => (xs === "log10" ? Math.log10(v) : v);
    const ty = (v: number) => (ys === "log10" ? Math.log10(v) : v);
    const [x0, x1] = extent(xv.map(tx));
    const [y0, y1] = extent(yv.map(ty));
    const ticks = (scale: AxisScale, lo: number, hi: number, count: number) => {
      if (scale === "linear") return niceTicks(lo, hi, count).map((v) => ({ v, at: v }));
      return logTicks(10 ** lo, 10 ** hi).map((v) => ({ v, at: Math.log10(v) }));
    };
    return {
      xs,
      ys,
      sx: (v: number) => M.l + ((tx(v) - x0) / (x1 - x0)) * (W - M.l - M.r),
      sy: (v: number) => H - M.b - ((ty(v) - y0) / (y1 - y0)) * (H - M.t - M.b),
      xt: ticks(xs, x0, x1, 6),
      yt: ticks(ys, y0, y1, 5),
    };
  }, [points, centers, xScale, yScale]);
  const xAt = (t: { v: number }) => sx(t.v);
  const yAt = (t: { v: number }) => sy(t.v);
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={ariaLabel}>
      {yt.map((t) => (
        <g key={`y${t.v}`}>
          <line x1={M.l} x2={W - M.r} y1={yAt(t)} y2={yAt(t)} className="grid" />
          <text x={M.l - 8} y={yAt(t) + 4} textAnchor="end" className="tick">{formatNumber(t.v, lang, 4)}</text>
        </g>
      ))}
      {xt.map((t) => (
        <g key={`x${t.v}`}>
          <line x1={xAt(t)} x2={xAt(t)} y1={M.t} y2={H - M.b} className="grid" />
          <text x={xAt(t)} y={H - M.b + 16} textAnchor="middle" className="tick">{formatNumber(t.v, lang, 4)}</text>
        </g>
      ))}
      <line x1={M.l} x2={W - M.r} y1={H - M.b} y2={H - M.b} className="axis" />
      <line x1={M.l} x2={M.l} y1={M.t} y2={H - M.b} className="axis" />
      <text x={(M.l + W - M.r) / 2} y={H - 6} textAnchor="middle" className="axis-label">{xs === "log10" ? `${xLabel} · ${logSuffix}` : xLabel}</text>
      <text transform={`translate(13 ${(M.t + H - M.b) / 2}) rotate(-90)`} textAnchor="middle" className="axis-label">{ys === "log10" ? `${yLabel} · ${logSuffix}` : yLabel}</text>
      {points.map((p, i) => (
        <g key={i}>
          <title>{`${grouped ? `${(p.group ?? 0) + 1} · ` : ""}${xLabel}: ${formatNumber(p.x, lang, 6)} · ${yLabel}: ${formatNumber(p.y, lang, 6)}`}</title>
          <Marker shape={grouped ? SHAPES[(p.group ?? 0) % SHAPES.length]! : "circle"} x={sx(p.x)} y={sy(p.y)} r={grouped ? 3.4 : 3.1} fill={grouped ? seriesColor(p.group ?? 0) : "var(--series-1)"} opacity={grouped ? 0.82 : 0.62} />
        </g>
      ))}
      {(centers ?? []).map((c) => (
        <g key={`c${c.group}`}>
          <title>{`${c.group + 1} · ${xLabel}: ${formatNumber(c.x, lang, 6)} · ${yLabel}: ${formatNumber(c.y, lang, 6)}`}</title>
          <circle cx={sx(c.x)} cy={sy(c.y)} r={9} fill="var(--bg)" stroke={seriesColor(c.group)} strokeWidth={2} />
          <text x={sx(c.x)} y={sy(c.y) + 3.6} textAnchor="middle" className="center-label">{c.group + 1}</text>
        </g>
      ))}
    </svg>
  );
}

export function Legend({ items }: { items: { group: number; label: string }[] }) {
  return (
    <ul className="legend">
      {items.map((it) => (
        <li key={it.group}>
          <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden>
            <Marker shape={SHAPES[it.group % SHAPES.length]!} x={7} y={7} r={4} fill={seriesColor(it.group)} opacity={1} />
          </svg>
          <span>{it.label}</span>
        </li>
      ))}
    </ul>
  );
}

/* ---------------------------------------------------------------- range rows (box + mean) */

export interface RangeRowData {
  key: string;
  label: string;
  stats: Stats;
  detail?: string;
}

export function RangeRows({ rows, ariaLabel, compact = false }: { rows: RangeRowData[]; ariaLabel: string; compact?: boolean }) {
  const { state } = useStudio();
  const lang = state.settings.language;
  const usable = rows.filter((r) => r.stats.min !== null && r.stats.max !== null);
  const lo = Math.min(...usable.map((r) => r.stats.min as number));
  const hi = Math.max(...usable.map((r) => r.stats.max as number));
  const [d0, d1] = usable.length ? extent([lo, hi]) : [0, 1];
  const rowH = compact ? 26 : 30;
  const labelW = compact ? 0 : 132;
  const w = compact ? 330 : 640;
  const plotL = compact ? 10 : labelW + 8;
  const plotR = compact ? w - 10 : w - 120;
  const h = Math.max(1, rows.length) * rowH + (compact ? 30 : 34);
  const sx = (v: number) => plotL + ((v - d0) / (d1 - d0)) * (plotR - plotL);
  const ticks = niceTicks(d0, d1, compact ? 4 : 6);
  return (
    <svg className={`chart ${compact ? "chart-mini" : ""}`} viewBox={`0 0 ${w} ${h}`} role="img" aria-label={ariaLabel}>
      {ticks.map((v) => (
        <g key={v}>
          <line x1={sx(v)} x2={sx(v)} y1={4} y2={h - 26} className="grid" />
          <text x={sx(v)} y={h - 10} textAnchor="middle" className="tick">{formatNumber(v, lang, 4)}</text>
        </g>
      ))}
      {rows.map((r, i) => {
        const y = 18 + i * rowH;
        const s = r.stats;
        const ok = s.min !== null && s.max !== null;
        return (
          <g key={r.key}>
            {!compact && <text x={labelW} y={y + 4} textAnchor="end" className="row-label">{r.label.length > 20 ? `${r.label.slice(0, 19)}…` : r.label}</text>}
            {ok && (
              <>
                <line x1={sx(s.min as number)} x2={sx(s.max as number)} y1={y} y2={y} className="whisker" />
                {s.q1 !== null && s.q3 !== null && (
                  <rect x={sx(s.q1)} y={y - 7} width={Math.max(1, sx(s.q3) - sx(s.q1))} height={14} rx={3} className="iqr" />
                )}
                {s.median !== null && <line x1={sx(s.median)} x2={sx(s.median)} y1={y - 8} y2={y + 8} className="median" />}
                {s.mean !== null && <polygon points={`${sx(s.mean)},${y - 5} ${sx(s.mean) + 5},${y} ${sx(s.mean)},${y + 5} ${sx(s.mean) - 5},${y}`} className="mean" />}
                {!compact && <text x={plotR + 14} y={y + 4} className="row-value">{formatNumber(s.mean, lang, 5)}</text>}
              </>
            )}
            {r.detail && <text x={w - 4} y={y + 4} textAnchor="end" className="row-detail">{r.detail}</text>}
          </g>
        );
      })}
    </svg>
  );
}

/* ---------------------------------------------------------------- histogram (display aid) */

export function HistogramBars({ edges, counts, ariaLabel }: { edges: number[]; counts: number[]; ariaLabel: string }) {
  const { state } = useStudio();
  const lang = state.settings.language;
  const w = 300;
  const h = 84;
  const max = Math.max(1, ...counts);
  const bw = (w - 8) / Math.max(1, counts.length);
  return (
    <svg className="chart chart-mini" viewBox={`0 0 ${w} ${h + 16}`} role="img" aria-label={ariaLabel}>
      {counts.map((c, i) => {
        const bh = (c / max) * (h - 6);
        return <rect key={i} x={4 + i * bw + 1} y={h - bh} width={Math.max(1, bw - 2)} height={bh} rx={2} className="bar" />;
      })}
      <line x1={4} x2={w - 4} y1={h} y2={h} className="axis" />
      <text x={4} y={h + 13} className="tick">{formatNumber(edges[0] ?? null, lang, 4)}</text>
      <text x={w - 4} y={h + 13} textAnchor="end" className="tick">{formatNumber(edges[edges.length - 1] ?? null, lang, 4)}</text>
    </svg>
  );
}
