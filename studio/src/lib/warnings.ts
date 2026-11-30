/**
 * Localized presentation of the Core's result warnings. The Core's strings (and the result hash that covers them)
 * are never edited: a warning is translated only when its code is known AND its text is exactly the text the Core
 * is known to write for that code. Anything else (an unknown code, changed wording) is shown verbatim, in the
 * Core's own language, never suppressed. The original text is always returned for display next to a translation.
 */
import type { Warning } from "../bridge/types";

/** Fixed Core texts, by code (axiom.result/1, policy axiom.policy/1). */
const KNOWN_FIXED: Record<string, string> = {
  not_causal: "a correlation coefficient does not establish causation",
  linear_only: "Pearson measures linear association only; zero does not imply independence",
  monotonic_only: "Spearman measures monotonic association (average ranks for ties)",
  small_groups_not_private: "small groups may identify individuals",
  descriptive_only: "group summaries are descriptive, not causal or population estimates",
  clusters_are_descriptive: "clusters are a descriptive partition of the sample, not validated classes",
  local_solution: "result is a local K-means solution; no global-optimum claim",
};

export type LocalizedWarning =
  | { kind: "fixed"; code: string; original: string }
  | { kind: "small_sample"; original: string; n: string }
  | { kind: "small_group"; original: string; group: string; n: string }
  | { kind: "verbatim"; original: string };

const SMALL_SAMPLE = /^fewer than (\d+) complete pairs$/;
// Python's repr() of the group key: single quotes unless the key contains one and no double quote.
const SMALL_GROUP = /^group (?:'(.*)'|"(.*)") has fewer than (\d+) valid values$/s;

export function classifyWarning(w: Warning): LocalizedWarning {
  const original = w.detail;
  if (KNOWN_FIXED[w.code] === original) return { kind: "fixed", code: w.code, original };
  if (w.code === "small_sample") {
    const m = SMALL_SAMPLE.exec(original);
    if (m) return { kind: "small_sample", original, n: m[1]! };
  }
  if (w.code === "small_group") {
    const m = SMALL_GROUP.exec(original);
    if (m) return { kind: "small_group", original, group: m[1] ?? m[2] ?? "", n: m[3]! };
  }
  return { kind: "verbatim", original };
}
