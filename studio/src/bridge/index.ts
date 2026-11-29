import type { Bridge } from "./bridge";
import { shellError } from "./bridge";
import { createDevBridge } from "./devBridge";
import { createTauriBridge } from "./tauriBridge";

/** Pick the bridge for this runtime. Without a bridge the interface says so; it never fakes an engine. */
export function createBridge(): Bridge {
  if (typeof window !== "undefined" && "__TAURI_INTERNALS__" in window) return createTauriBridge();
  if (import.meta.env.DEV) {
    const dev = createDevBridge();
    if (dev) return dev;
  }
  const none = async () => shellError("no_bridge", "The desktop bridge is not available in this environment.");
  return {
    kind: "none",
    call: none as Bridge["call"],
    pickCsv: async () => null,
    pickSave: async () => null,
    pickPackFolder: async () => null,
    grantSample: async () => null,
    buildInfo: async () => null,
    status: async () => ({ state: "failed", detail: "no_bridge", restarts: 0, last_messages: [] }),
    restart: async () => ({ state: "failed", detail: "no_bridge", restarts: 0, last_messages: [] }),
    onStatus: () => () => undefined,
    onFileDropped: () => () => undefined,
    onDrag: () => () => undefined,
  };
}
export type { Bridge } from "./bridge";
