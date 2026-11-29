import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import type { Bridge, Unsubscribe } from "./bridge";
import type { BuildInfo, Granted, Reply, ShellStatus } from "./types";

const STATUS_EVENT = "axiom://service-status";
const DROP_EVENT = "axiom://file-dropped";
const DRAG_EVENT = "axiom://drag";

function subscribe<T>(event: string, cb: (payload: T) => void): Unsubscribe {
  let off: (() => void) | null = null;
  let cancelled = false;
  void listen<T>(event, (e) => cb(e.payload)).then((fn) => {
    if (cancelled) fn();
    else off = fn;
  });
  return () => {
    cancelled = true;
    off?.();
  };
}

export function createTauriBridge(): Bridge {
  return {
    kind: "tauri",
    call: <T,>(op: string, params: Record<string, unknown> = {}, fileId?: string) =>
      invoke<Reply<T>>("service_call", { op, params, fileId: fileId ?? null }),
    pickCsv: () => invoke<Granted | null>("pick_csv"),
    pickSave: (suggestedName) => invoke<Granted | null>("pick_save", { suggestedName }),
    pickPackFolder: () => invoke<Granted | null>("pick_pack_folder"),
    grantSample: () => invoke<Granted | null>("grant_sample"),
    buildInfo: () => invoke<BuildInfo>("build_info").then((b) => (b.available ? b : null)).catch(() => null),
    status: () => invoke<ShellStatus>("service_status"),
    restart: () => invoke<ShellStatus>("service_restart"),
    onStatus: (cb) => subscribe<ShellStatus>(STATUS_EVENT, cb),
    onFileDropped: (cb) => subscribe(DROP_EVENT, cb),
    onDrag: (cb) => subscribe<{ over: boolean }>(DRAG_EVENT, (p) => cb(p.over)),
  };
}
