import type { Bridge } from "../bridge";
import type { Op } from "../bridge/ops";
import type { Granted, Reply, ShellStatus } from "../bridge/types";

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
  modes: { manual: { state: "available" }, rules: { state: "available", version: "axiom.rules/0.1" }, ax01: { state: "unavailable", reason: "not_connected" } },
  limits: { max_bytes: 1, max_rows: 1, max_columns: 1, max_k: 64 },
  settings: { theme: "dark", language: "en", left_collapsed: false, inspector_collapsed: false, left_width: 232, inspector_width: 312 },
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

export function scriptedBridge(): FakeBridge {
  return new FakeBridge()
    .on("hello", () => ok(HELLO))
    .on("list_datasets", () => ok({ active: null, datasets: [] }))
    .on("ax01_status", () => ok({ state: "unavailable", reason: "not_connected", detail: "none", states: [] }))
    .on("list_recent", () => ok({ persistent: true, items: [] }))
    .on("set_settings", (p) => ok({ settings: { ...HELLO.settings, ...(p.patch as object) }, persistent: true }));
}
