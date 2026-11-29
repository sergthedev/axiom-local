import type { Bridge } from "../bridge";
import { ALLOWED_OPS, type Op } from "../bridge/ops";
import type { BuildInfo, Granted, Reply, ShellStatus } from "../bridge/types";

/**
 * TEST DOUBLE ONLY. Records calls and returns whatever a test scripts. It exists to test the
 * interface's own behaviour (what it sends, what it refuses to send, how it shows an error). It is
 * never used by the application, and no test treats its payloads as analysis results.
 */
export type Handler = (params: Record<string, unknown>, fileId?: string) => Reply<unknown> | Promise<Reply<unknown>>;

export class FakeBridge implements Bridge {
  readonly kind = "tauri" as const;
  calls: { op: Op; params: Record<string, unknown>; fileId?: string }[] = [];
  handlers = new Map<Op, Handler>();
  statusListeners = new Set<(s: ShellStatus) => void>();
  dropListeners = new Set<(d: { file_id?: string; name: string; rejected?: boolean }) => void>();
  picked: Granted | null = { file_id: "g1", name: "data.csv" };

  on(op: Op, handler: Handler) {
    this.handlers.set(op, handler);
    return this;
  }
  count(op: Op) {
    return this.calls.filter((c) => c.op === op).length;
  }
  async call<T>(op: Op, params: Record<string, unknown> = {}, fileId?: string): Promise<Reply<T>> {
    this.calls.push({ op, params, fileId });
    const handler = this.handlers.get(op);
    if (!handler) return { ok: false, error: { code: "unscripted", message: op, type: "Test", details: {} } };
    return (await handler(params, fileId)) as Reply<T>;
  }
  pickCsv = async () => this.picked;
  pickSave = async () => ({ file_id: "s1", name: "out.json" });
  buildInfo = async (): Promise<BuildInfo | null> => null;
  pickPackFolder = async () => ({ file_id: "p1", name: "ax01-pack" });
  grantSample = async () => ({ file_id: "gs", name: "synthetic_regions.csv" });
  status = async (): Promise<ShellStatus> => ({ state: "running", detail: "", restarts: 0, last_messages: [] });
  restart = async () => this.status();
  onStatus(cb: (s: ShellStatus) => void) {
    this.statusListeners.add(cb);
    return () => this.statusListeners.delete(cb);
  }
  onFileDropped(cb: (d: { file_id?: string; name: string; rejected?: boolean }) => void) {
    this.dropListeners.add(cb);
    return () => this.dropListeners.delete(cb);
  }
  onDrag = () => () => undefined;
}

export const ok = <T,>(result: T): Reply<T> => ({ ok: true, result });
export const err = (code: string, message = code, details: Record<string, unknown> = {}): Reply<never> => ({
  ok: false,
  error: { code, message, type: "Test", details },
});

export const HELLO = {
  protocol: "axiom.studio/1",
  service_version: "0.1.0",
  axiom_version: "0.0.0",
  guard_policy: "axiom.guard-policy/2",
  plan_policy: "axiom.policy/1",
  plan_schema: "axiom.plan/1",
  persistence: { available: true },
  capabilities: { schema: "axiom.studio-capabilities/1", operations: [...ALLOWED_OPS], ax01_worker_protocol: "axiom.ax01-worker/1", storage: { schema: "axiom.studio-store/1", available: true, migrated_from: null, incompatible: null }, components: {} },
  modes: { manual: { state: "available" }, rules: { state: "available", version: "axiom.rules/0.1" }, ax01: { state: "not_installed", reason: "not_installed" } },
  limits: { max_bytes: 1, max_rows: 1, max_columns: 1, max_k: 64 },
  settings: { theme: "dark", language: "en", left_collapsed: false, inspector_collapsed: false, ax01_autoload: true, insights_enabled: true, insights_auto_model: false, left_width: 232, inspector_width: 312 },
};

export const DATASET = {
  dataset_id: "d1",
  name: "data.csv",
  n_rows: 10,
  n_columns: 3,
  n_bytes: 100,
  raw_sha256: "a".repeat(64),
  dataset_sha256: "b".repeat(64),
  schema_sha256: "c".repeat(64),
  n_blank_lines: 0,
  n_all_empty_records: 0,
  loaded_utc: "2026-11-29T00:00:00+00:00",
  profile: { encoding: "utf-8", delimiter: ",", decimal: "." },
  columns: [
    { id: "c1", name: "group", display_name: "group", kind: "text", n_missing: 0, n_distinct: 3 },
    { id: "c2", name: "x", display_name: "x", kind: "numeric", n_missing: 1, n_distinct: null },
    { id: "c3", name: "y", display_name: "y", kind: "numeric", n_missing: 0, n_distinct: null },
  ],
  collisions: [],
  active: true,
};

export const VIEW = {
  token: "T".repeat(32),
  confirmation_digest: "d".repeat(64),
  source: "manual",
  operation: "relate",
  columns: [
    { role: "x", id: "c2", name: "x", kind: "numeric" },
    { role: "y", id: "c3", name: "y", kind: "numeric" },
  ],
  parameters: { method: "pearson" },
  missing_values: "Rows with a missing value in either column are excluded and counted.",
  plan: { schema_version: "axiom.plan/1", operation: "relate", x: "x", y: "y", method: "pearson" },
  plan_sha256: "e".repeat(64),
  dataset_raw_sha256: "a".repeat(64),
  dataset_logical_sha256: "b".repeat(64),
  schema_sha256: "c".repeat(64),
  policy_version: "axiom.policy/1",
  guard_policy_version: "axiom.guard-policy/2",
  ttl_seconds: 900,
};

export const AX01_PACK = {
  pack_id: "ax01-tr04-qwen3-1.7b",
  pack_version: "0.1.0",
  display_name: "AX-01 (exploratory adapter on Qwen3-1.7B)",
  note: "exploratory: task accuracy unmeasured",
  model: { repo_id: "Qwen/Qwen3-1.7B", revision: "70d244cc86ccca08cf5af4e1e306ecf908b1ad5e", dtype: "bfloat16" },
  adapter: { sha256: "233de39937a249874791bb3936ce3317df9525f9e3d5e0317f86b9f4e0ec15ec", config_sha256: "f3aaa07b59a559189cbcd2af64f90ade46560fc6787eb21a63c9e54282ce3541", tensors: 32, parameters: 458752 },
  runtime: { python: "3.12", packages: { mlx: "0.32.4", "mlx-lm": "0.32.2" } },
  prompt: { version: "axiom.prompt/1", enable_thinking: false },
  decoding: { sampler: "greedy", max_new_tokens: 256, stop_token_ids: [151643, 151645] },
};
export const ax01Status = (state: string, extra: Record<string, unknown> = {}) => ({
  state,
  phase: null,
  reason: state,
  error: null,
  pack: state === "not_installed" || state === "unsupported" ? null : AX01_PACK,
  protocol: "axiom.ax01-worker/1",
  worker: null,
  limits: { mlx_peak_gb: 10, rss_gb: 11, swap_growth_gb: 2, request_timeout_s: 45, max_new_tokens: 256 },
  verification: null,
  last_load: null,
  last_request: null,
  requests_made: 0,
  monitor: null,
  states: [],
  ...extra,
});
export const AX01_NOT_INSTALLED = ax01Status("not_installed");

export function scriptedBridge(): FakeBridge {
  return new FakeBridge()
    .on("hello", () => ok(HELLO))
    .on("list_datasets", () => ok({ active: null, datasets: [] }))
    .on("ax01_status", () => ok(AX01_NOT_INSTALLED))
    .on("list_recent", () => ok({ persistent: true, items: [] }))
    .on("set_settings", (p) => ok({ settings: { ...HELLO.settings, ...(p.patch as object) }, persistent: true }));
}
