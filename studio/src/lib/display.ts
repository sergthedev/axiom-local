/**
 * Display-only helpers. Nothing here computes a statistic or changes what the Core receives: they decide how a
 * value is written, in which order rows are shown, and which columns a form proposes first.
 */
import type { Language } from "../bridge/types";
import { formatNumber } from "./format";

const YEAR_NAME = /(^|[^a-z0-9ıçğöşü])(year|yil|yıl|yili|yılı)([^a-z0-9ıçğöşü]|$)/;

/** A column whose name says it holds years (year, Year, yıl, yil, fiscal_year …); "years_of_schooling" is a measure, not a year. */
export function isYearLike(name: string): boolean {
  const spaced = name.replace(/[_\-.]/g, " ");
  return YEAR_NAME.test(spaced.toLowerCase()) || YEAR_NAME.test(spaced.toLocaleLowerCase("tr"));
}

/** A cell as it is shown in a table: years without a thousands separator, other numbers as usual. */
export function formatCell(value: number, column: string, language: Language): string {
  if (Number.isInteger(value) && Math.abs(value) < 10000 && isYearLike(column)) return String(value);
  return formatNumber(value, language, 10);
}

/** Numeric columns a form should offer first: year-like columns go last (they are usually an index, not a measure). */
export function preferAnalytic<T extends { name: string }>(columns: T[]): T[] {
  const analytic = columns.filter((c) => !isYearLike(c.name));
  return analytic.length >= 2 ? [...analytic, ...columns.filter((c) => isYearLike(c.name))] : columns;
}

export type GroupOrder = "name" | "mean" | "median" | "size";

export function collator(language: Language): Intl.Collator {
  return new Intl.Collator(language === "tr" ? "tr" : "en", { sensitivity: "base", numeric: true });
}

/**
 * Groups in a display order. Name follows the language's alphabet (Turkish İ after I); the statistics sort
 * high to low with undefined values last. A copy is returned: the Core result is never reordered in place.
 */
export function orderGroups<G extends { key: string; n_valid: number; stats: { mean: number | null; median: number | null } }>(groups: readonly G[], order: GroupOrder, language: Language): G[] {
  const byName = collator(language);
  const name = (a: G, b: G) => byName.compare(a.key, b.key);
  const desc = (v: (g: G) => number | null) => (a: G, b: G) => {
    const x = v(a), y = v(b);
    if (x === null && y === null) return name(a, b);
    if (x === null) return 1;
    if (y === null) return -1;
    return y - x || name(a, b);
  };
  const cmp = order === "name" ? name : order === "mean" ? desc((g) => g.stats.mean) : order === "median" ? desc((g) => g.stats.median) : desc((g) => g.n_valid);
  return [...groups].sort(cmp);
}
