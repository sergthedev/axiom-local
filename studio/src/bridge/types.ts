/** Payload types of the Studio service protocol `axiom.studio/1` (see src/axiom_studio/service.py). */

export type ColumnKind = "numeric" | "text";
export type OperationName = "inspect" | "relate" | "compare" | "cluster" | "corr_matrix";
export type ThemeSetting = "dark" | "light" | "system";
export type Language = "en" | "tr";

export interface ServiceFailure {
  code: string;
  message: string;
  type: string;
  details: Record<string, unknown>;
}
export type Reply<T> = { ok: true; result: T } | { ok: false; error: ServiceFailure };

export interface Settings {
  theme: ThemeSetting;
  language: Language;
  left_collapsed: boolean;
  inspector_collapsed: boolean;
  /** Load AX-01 once after the intro and the Core handshake (owner build default: on). */
  ax01_autoload: boolean;
  /** Show the Insights section on the Results screen. */
  insights_enabled: boolean;
  /** Ask AX-01 to prioritise insights automatically (off: only when asked). */
  insights_auto_model: boolean;
  left_width: number;
  inspector_width: number;
}

export interface Hello {
  protocol: string;
  service_version: string;
  axiom_version: string;
  guard_policy: string;
  plan_policy: string;
  plan_schema: string;
  persistence: { available: boolean };
  capabilities?: {
    schema: string;
    operations: string[];
    ax01_worker_protocol: string;
    storage: { schema: string; available: boolean; migrated_from: number | null; incompatible: { code: string; supported: number } | null };
    components: Record<string, string | string[]>;
  };
  modes: {
    manual: { state: string };
    rules: { state: string; version: string };
    ax01: { state: string; reason: string | null };
  };
  limits: { max_bytes: number; max_rows: number; max_columns: number; max_k: number };
  settings: Settings;
}

export interface EngineStatus {
  axiom_version: string;
  python: string;
  implementation: string;
  os: string;
  machine: string;
  packages: Record<string, string>;
  /** Outside a source checkout (the packaged app) commit and dirty are `{status: "unavailable"}` markers. */
  code: { commit?: unknown; dirty?: unknown; package_files_sha256?: string | null };
  persistence: { available: boolean };
}

export interface ProbeColumn {
  index: number;
  name: string;
  proposed_kind: ColumnKind;
  n_sampled: number;
  n_empty: number;
  examples: string[];
  caution: string | null;
}
export interface ProbeNote {
  code: string;
  [key: string]: unknown;
}
export interface Probe {
  name: string;
  file_size: number;
  encoding: "utf-8" | "utf-8-sig";
  bom: boolean;
  delimiter: "," | ";" | null;
  decimal: "." | "," | null;
  needs_choice: ("delimiter" | "decimal")[];
  header_error: { code: string; message: string } | null;
  n_columns: number;
  sample_records: number;
  sample_truncated: boolean;
  columns: ProbeColumn[];
  sample_rows: string[][];
  notes: ProbeNote[];
  supported: {
    encodings: string[];
    delimiters: string[];
    decimals: string[];
    decimal_comma_requires: string;
  };
}

export interface CsvProfileInput {
  encoding: "utf-8" | "utf-8-sig";
  delimiter: "," | ";";
  decimal: "." | ",";
  columns: { name: string; kind: ColumnKind }[];
}

export interface DatasetColumn {
  id: string;
  name: string;
  display_name: string;
  kind: ColumnKind;
  n_missing: number;
  n_distinct: number | null;
}
export interface DatasetSummary {
  dataset_id: string;
  name: string;
  n_rows: number;
  n_columns: number;
  n_bytes: number;
  raw_sha256: string;
  dataset_sha256: string;
  schema_sha256: string;
  n_blank_lines: number;
  n_all_empty_records: number;
  loaded_utc: string;
  profile: { encoding: string; delimiter: string; decimal: string };
  columns: DatasetColumn[];
  collisions: string[][];
  active: boolean;
}
export interface DatasetList {
  active: string | null;
  datasets: DatasetSummary[];
}
export interface PreviewRows {
  offset: number;
  n_rows: number;
  rows: (string | number | null)[][];
  first_ordinal: number;
}

export type PlanInput =
  | { operation: "inspect"; columns: string[] }
  | { operation: "relate"; x: string; y: string; method: "pearson" | "spearman" }
  | { operation: "compare"; group_by: string; measure: string }
  | {
      operation: "cluster";
      features: string[];
      k: number;
      seed?: number;
      n_init?: number;
      max_iter?: number;
      tol?: number;
    }
  | { operation: "corr_matrix"; columns: string[]; method: "pearson" | "spearman"; missing: "pairwise" | "listwise" };

export interface ConfirmationView {
  token: string;
  confirmation_digest: string;
  source: string;
  operation: OperationName;
  columns: { role: string; id: string; name: string; kind: ColumnKind }[];
  parameters: Record<string, unknown>;
  missing_values: string;
  plan: Record<string, unknown>;
  plan_sha256: string;
  dataset_raw_sha256: string;
  dataset_logical_sha256: string;
  schema_sha256: string;
  policy_version: string;
  guard_policy_version: string;
  ttl_seconds: number;
}

export type ReviewStatus =
  | "cancelled"
  | "router_unavailable"
  | "router_timeout"
  | "router_error"
  | "stale_response"
  | "invalid_json"
  | "invalid_candidate"
  | "semantic_invalid"
  | "binding_rejected"
  | "clarify"
  | "reject"
  | "awaiting_confirmation";

export interface Review {
  status: ReviewStatus;
  code: string | null;
  reason: string | null;
  details: Record<string, unknown>;
  confirmation: ConfirmationView | null;
  router?: { name: string; version?: string; pack_id?: string; pack_version?: string; model_revision?: string; adapter_sha256?: string; prompt?: string };
  metrics?: Ax01Metrics;
  router_input?: { request: string; schema: { columns: { id: string; name: string; type: string }[] } };
  candidate_text?: string;
  /** Additive local diagnostic (INT-001B T1): closed identifiers and a bilingual reason; never model text. */
  diagnostic?: Diagnostic;
}

/** `axiom.diagnostic/1`: what happened and which route produced it, from closed allow-lists only. */
export interface Diagnostic {
  version: string;
  kind: "planner" | "insight";
  /** Stable identifier such as `planner.semantic_invalid.wrong_column_kind`. */
  id: string;
  outcome: string;
  code: string | null;
  /** The route the request was handed to; null when none was used. */
  route: "manual" | "rules" | "model" | null;
  route_version: string | null;
  pack: { pack_id: string; pack_version: string } | null;
  message: { en: string; tr: string };
}

/* ---- Core result payloads (axiom.result/1) ---- */
export interface Stats {
  min: number | null;
  max: number | null;
  mean: number | null;
  median: number | null;
  q1: number | null;
  q3: number | null;
  iqr: number | null;
  sample_sd: number | null;
  sample_variance: number | null;
}
export interface Warning {
  code: string;
  detail: string;
}
export interface InspectColumn {
  name: string;
  kind: ColumnKind;
  n_total: number;
  n_valid: number;
  n_missing: number;
  stats?: Stats;
  undefined?: Record<string, string>;
}
export interface InspectResult {
  n_rows: number;
  n_blank_lines: number;
  n_all_empty_records: number;
  columns: InspectColumn[];
}
export interface RelateResult {
  x: string;
  y: string;
  method: "pearson" | "spearman";
  n_rows_total: number;
  n_used: number;
  n_excluded: number;
  excluded_missing_x_only: number;
  excluded_missing_y_only: number;
  excluded_missing_both: number;
  coefficient: number | null;
  undefined: { code: string; columns: string[] } | null;
  minimum_n: number;
}
export interface CompareGroup {
  key: string;
  n_total: number;
  n_valid: number;
  n_missing: number;
  stats: Stats;
  undefined: Record<string, string>;
}
export interface CompareResult {
  group_by: string;
  measure: string;
  n_rows_total: number;
  n_missing_group_key: number;
  n_groups: number;
  groups: CompareGroup[];
}
export interface ClusterInfo {
  id: number;
  size: number;
  centroid_standardized: number[];
  original_units: Record<string, { mean: number; min: number; max: number }>;
}
export interface ClusterResult {
  features: string[];
  k: number;
  n_rows_total: number;
  n_eligible: number;
  n_excluded: number;
  scaler: { kind: string; mean: number[]; scale: number[] };
  solver: Record<string, unknown>;
  inertia_standardized: number;
  clusters: ClusterInfo[];
  postconditions: Record<string, boolean>;
  diagnostics: Record<string, boolean>;
}
/** `axiom.result.corr_matrix/1` (Issue #34): every matrix is p x p in the selected column order. */
export interface CorrMatrixUndefined {
  code: string;
  columns: string[];
}
export interface CorrMatrixResult {
  result_version: string;
  method_id: string;
  method: "pearson" | "spearman";
  missing: "pairwise" | "listwise";
  columns: string[];
  n_rows_total: number;
  minimum_n: number;
  coefficients: (number | null)[][];
  n: number[][];
  undefined: (CorrMatrixUndefined | null)[][];
  per_column: { name: string; n_valid: number; n_missing: number }[];
  listwise: { n_used: number; n_excluded: number; excluded: { row_ordinals: number[]; row_ordinals_truncated: boolean } } | null;
  psd_diagnostic: {
    status: "computed" | "not_computed";
    reason: string | null;
    min_eigenvalue: number | null;
    tolerance: number | null;
    classification: "negative_eigenvalue_beyond_tolerance" | "inconclusive_within_tolerance" | "no_negative_eigenvalue_beyond_tolerance" | null;
  };
}
export interface ResultCore {
  schema_version: string;
  serializer: string;
  policy_version: string;
  operation: OperationName;
  inputs: {
    raw_sha256: string;
    dataset_sha256: string;
    plan_sha256: string;
    n_rows: number;
    columns: { name: string; kind: ColumnKind }[];
  };
  plan: Record<string, unknown>;
  result: Record<string, unknown>;
  warnings: Warning[];
}

export interface Check {
  id: string;
  kind: string;
  evidence: string;
  status: string;
  detail: string;
}
export interface ReplayEntry {
  verdict: string;
  ran_utc: string;
  runs_requested: number;
  environment_status: string | null;
  checks: Check[];
}
export interface PassportPayload {
  passport_sha256: string;
  passport_version: string;
  identity: Record<string, string>;
  environment: {
    python: string;
    os: string;
    machine: string;
    packages: Record<string, string>;
    code: { commit?: unknown; dirty?: unknown };
  };
  execution: { mode?: string; workspace?: string; timing_seconds?: Record<string, number> };
  verification: Check[];
  integrity: Check[];
  matches_confirmed_result: boolean | null;
  replays: ReplayEntry[];
}
export interface AnalysisPayload {
  analysis_id: string;
  created_utc: string;
  provenance: "executed" | "saved_file";
  dataset_name: string;
  dataset_loaded: string | null;
  source: string;
  operation: OperationName;
  result_sha256: string;
  core: ResultCore;
  confirmation: ConfirmationView | null;
  compute_seconds: number | null;
  saved: boolean;
  save_error: string | null;
  passport: PassportPayload | null;
}

export interface RecentItem {
  result_sha256: string;
  passport_sha256?: string;
  operation: OperationName;
  dataset_name: string;
  n_rows: number;
  created_utc: string;
  source: string;
  plan: Record<string, unknown>;
}

export interface Histogram {
  column: string;
  n_valid: number;
  /** Absent in payloads from an older service: then the bin edges must not be presented as the data range. */
  n_missing?: number;
  /** The actual smallest and largest valid value (null without a finite valid value). Not the bin edges. */
  min?: number | null;
  max?: number | null;
  /** Every valid value is equal: there is no distribution to draw. */
  constant?: boolean;
  /** Why bars could not be drawn (no_valid_values, non_finite_values, range_overflow), or null. */
  unavailable?: string | null;
  edges: number[];
  counts: number[];
  kind: "display_histogram";
}
/** Extent and logarithmic-axis eligibility over every represented value (never just the drawn sample). */
export interface AxisDomain {
  n: number;
  min: number | null;
  max: number | null;
  n_non_positive: number;
  log_ok: boolean;
  reason: "no_values" | "non_finite" | "non_positive_values" | null;
}
export interface PlotDomain {
  x: AxisDomain;
  y: AxisDomain;
}
export interface ClusterMemberRow {
  ordinal: number;
  /** Zero-based cluster id; shown as id + 1 like the chart. Null for a row left out of the clustering. */
  cluster: number | null;
  label?: string | number | null;
  features?: Record<string, number | null>;
}
export interface ClusterMembers {
  scope: "members" | "excluded";
  k: number;
  n_rows_total: number;
  n_eligible: number;
  n_excluded: number;
  cluster_counts: number[];
  features: string[];
  dataset_loaded: boolean;
  label_column: string | null;
  columns: { name: string; kind: ColumnKind }[];
  query: string;
  cluster: number | null;
  offset: number;
  limit: number;
  total_matching: number;
  rows: ClusterMemberRow[];
  label_convention: string;
}
export interface EligibilityReason {
  code: string;
  column: string | null;
  n: number;
}
export interface EligibilityPreview {
  operation: OperationName;
  unit: "rows" | "cells";
  exact: boolean;
  n_total: number;
  n_used?: number;
  n_excluded?: number;
  reasons: EligibilityReason[];
  rule: string;
  plan_sha256: string;
  dataset_sha256: string;
  k?: number;
  enough_rows?: boolean;
  per_column?: { column: string; n_missing: number; n_valid?: number; below_minimum?: boolean }[];
  /** Correlation matrix only. */
  missing?: "pairwise" | "listwise";
  method?: "pearson" | "spearman";
  n_columns?: number;
  n_pairs?: number;
  minimum_n?: number;
  n_pair_min?: number;
  n_pair_max?: number;
  n_pairs_below_minimum?: number;
  n_groups?: number;
  n_measure_missing?: number;
  n_measure_valid?: number;
  columns?: { column: string; n_valid: number; n_missing: number }[];
}
export type PlotData =
  | {
      kind: "scatter";
      x: string;
      y: string;
      n_used: number;
      n_shown: number;
      sampled: boolean;
      sampling: string;
      points: [number, number][];
      domain: PlotDomain;
    }
  | {
      kind: "cluster_scatter";
      x: string;
      y: string;
      features: string[];
      n_used: number;
      n_shown: number;
      sampled: boolean;
      sampling: string;
      points: [number, number, number][];
      centers: [number, number][];
      domain: PlotDomain;
    }
  | { kind: "histograms"; histograms: Histogram[] };

export type Ax01State =
  | "unsupported"
  | "not_installed"
  | "installed"
  | "installing"
  | "verifying"
  | "loading"
  | "ready"
  | "busy"
  | "unloading"
  | "error";

export interface Ax01Metrics {
  status?: string;
  wall_ms?: number;
  elapsed_ms?: number | null;
  prompt_tokens?: number | null;
  generation_tokens?: number | null;
  finish_reason?: string | null;
  generation_tps?: number | null;
  mlx_peak_bytes?: number | null;
  mlx_active_bytes?: number | null;
  rss_peak_gb?: number | null;
}

/** The real state of the optional local model, as the service reports it. Nothing here is assumed. */
export interface Ax01Status {
  state: Ax01State;
  phase: string | null;
  reason: string | null;
  error: { code: string; message: string } | null;
  pack: {
    pack_id: string;
    pack_version: string;
    display_name: string | null;
    note: string | null;
    model: { repo_id: string; revision: string; dtype: string | null };
    adapter: { sha256: string; config_sha256: string; tensors: number; parameters: number };
    runtime: { python: string; packages: Record<string, string> };
    prompt: { version: string; enable_thinking: boolean };
    decoding: { sampler: string; max_new_tokens: number; stop_token_ids: number[] };
  } | null;
  protocol: string;
  worker: { python: string | null; mlx: string | null; "mlx-lm": string | null; network_guard: boolean | null } | null;
  limits: { mlx_peak_gb: number; rss_gb: number; swap_growth_gb: number; request_timeout_s: number; max_new_tokens: number };
  /** What was actually verified for the loaded model; null unless it is ready. */
  verification: {
    files_hashed: number;
    bytes_hashed: number;
    model_revision: string;
    adapter_sha256: string;
    worker_protocol: string | null;
    worker_python: string | null;
    offline_confirmed: boolean;
    socket_guard: boolean;
    adapter_tensors: number | null;
    adapter_parameters: number | null;
    adapter_all_finite: boolean | null;
    adapter_equals_saved_file: boolean | null;
    stop_token_ids: number[] | null;
    generated_tokens_during_load: number;
  } | null;
  last_load: {
    seconds: number | null;
    wall_seconds: number | null;
    mlx_active_bytes: number | null;
    mlx_peak_bytes: number | null;
    rss_gb: number | null;
    swap_used_gb: number | null;
    baseline_swap_gb: number | null;
  } | null;
  last_request: Ax01Metrics | null;
  requests_made: number;
  monitor: { samples: number; peak_rss_gb: number } | null;
  states: string[];
}

export interface ShellStatus {
  state: "starting" | "running" | "exited" | "failed";
  detail: string;
  restarts: number;
  last_messages: string[];
}
export interface Granted {
  file_id: string;
  name: string;
}

/** `Contents/Resources/BUILD.json` of the packaged app (absent in development launches). */
export interface BuildInfo {
  available: boolean;
  app?: string;
  app_version?: string;
  built_utc?: string;
  source_commit?: string;
  source_dirty?: boolean;
  architecture?: string;
  signing?: string;
  intro_video_sha256?: string;
}

/* ---------------------------------------------------------------- AX-01 Insights (interpretation layer) */

export type InsightContextTag =
  | "output_per_capita" | "income" | "education" | "unemployment"
  | "investment" | "inflation" | "population" | "geographic_region";
export const INSIGHT_CONTEXT_TAGS: InsightContextTag[] = [
  "output_per_capita", "income", "education", "unemployment", "investment", "inflation", "population", "geographic_region",
];
export interface InsightContextEntry { column: string; tag: InsightContextTag }
export interface InsightDoc {
  version: string;
  language: Language;
  operation: OperationName;
  /** "deterministic": templates over Core facts. "ax01": the model only selected and ordered the same items. */
  source: "deterministic" | "ax01";
  fallback: string | null;
  headline: string;
  findings: { id: string; text: string; evidence: string[]; core: boolean }[];
  hypotheses: { id: string; text: string; economic: boolean; label: "hypothesis" }[];
  limitations: { id: string; text: string }[];
  next: { id: string; text: string; plan: PlanInput | null; kind: "analysis" | "future_research" }[];
  notices: string[];
  evidence: { id: string; kind: string; path: string; columns: string[]; values: Record<string, unknown> }[];
  context: InsightContextEntry[];
  truncated: string[];
  identity: { result_sha256: string | null; template_version: string; catalogue_version: string; insight_sha256: string };
  model: { pack_id: string; pack_version: string; adapter_sha256: string; prompt: string; elapsed_ms: number | null } | null;
}
export interface InsightReply {
  status: "ok" | "fallback" | "cancelled";
  insight: InsightDoc;
  cached: boolean;
  error?: string;
  diagnostic?: Diagnostic;
}
