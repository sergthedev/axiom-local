import type { Language } from "../bridge/types";
import { localeOf } from "../i18n";

export const MINUS = "\u2212";

/**
 * The typographic minus (U+2212) for a negative value written for people. Only a leading sign is changed:
 * hyphens inside identifiers, ranges, hashes and exponents are never touched, and machine-readable text
 * (exact values in `fullNumber`, exports, plans, editable inputs) stays ASCII.
 */
export function withTypographicMinus(text: string): string {
  return text.startsWith("-") ? `${MINUS}${text.slice(1)}` : text;
}

/** Display formatting only. The exact value is always available through `fullNumber`. */
export function formatNumber(value: number | null | undefined, language: Language, digits = 6): string {
  if (value === null || value === undefined) return "—";
  if (!Number.isFinite(value)) return String(value);
  if (value === 0) return "0"; // negative zero is shown as 0, never "-0"
  const abs = Math.abs(value);
  if (abs < 1e-4 || abs >= 1e9) return withTypographicMinus(value.toExponential(Math.max(0, digits - 1)).replace(/\.?0+e/, "e"));
  return withTypographicMinus(new Intl.NumberFormat(localeOf(language), { maximumSignificantDigits: digits, signDisplay: "negative" }).format(value));
}

/** Elapsed seconds with one decimal (a measured wall time, never an estimate). */
export function formatSeconds(seconds: number, language: Language): string {
  return `${new Intl.NumberFormat(localeOf(language), { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(seconds)} s`;
}

/** Full-precision shortest round-trip representation (what the engine stored). */
export function fullNumber(value: number | null | undefined): string {
  return value === null || value === undefined ? "" : String(value);
}

export function formatInteger(value: number, language: Language): string {
  return new Intl.NumberFormat(localeOf(language)).format(value);
}

export function shortHash(hash: string): string {
  return hash.length > 20 ? `${hash.slice(0, 10)}…${hash.slice(-6)}` : hash;
}

export function formatBytes(bytes: number, language: Language): string {
  const units = ["B", "KB", "MB", "GB"];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  const text = new Intl.NumberFormat(localeOf(language), { maximumFractionDigits: unit === 0 ? 0 : 1 }).format(value);
  return `${text} ${units[unit]}`;
}

export function formatDateTime(iso: string, language: Language): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat(localeOf(language), { dateStyle: "medium", timeStyle: "short" }).format(date);
}

export const isMac = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
export const modKey = isMac ? "⌘" : "Ctrl";

/** The Core marks information it could not observe as `{status: "unavailable", reason}` instead of a value. */
export interface UnavailableMarker {
  status: "unavailable";
  reason?: string;
}

/** A string from a field that may be a value, null, or an "unavailable" marker (never throws). */
export function textOrNull(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}

/** A boolean from a field that may be a value, null, or an "unavailable" marker (never throws). */
export function boolOrNull(value: unknown): boolean | null {
  return typeof value === "boolean" ? value : null;
}
