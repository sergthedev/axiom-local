import type { BuildInfo, Granted, Reply, ShellStatus } from "./types";
import type { Op } from "./ops";

export type Unsubscribe = () => void;

/** The only door between the interface and the engine. There is no other way to compute or read a file. */
export interface Bridge {
  readonly kind: "tauri" | "dev" | "none";
  call<T>(op: Op, params?: Record<string, unknown>, fileId?: string): Promise<Reply<T>>;
  pickCsv(): Promise<Granted | null>;
  pickSave(suggestedName: string): Promise<Granted | null>;
  /** Native "choose folder" dialog for an AX-01 model pack; the web view only ever holds an opaque grant. */
  pickPackFolder(): Promise<Granted | null>;
  grantSample(): Promise<Granted | null>;
  /** The packaged app's build record; null when the bridge has none (development). */
  buildInfo(): Promise<BuildInfo | null>;
  status(): Promise<ShellStatus>;
  restart(): Promise<ShellStatus>;
  onStatus(cb: (s: ShellStatus) => void): Unsubscribe;
  onFileDropped(cb: (d: { file_id?: string; name: string; rejected?: boolean }) => void): Unsubscribe;
  onDrag(cb: (over: boolean) => void): Unsubscribe;
}

export function shellError(code: string, message: string): Reply<never> {
  return { ok: false, error: { code, message, type: "ShellError", details: {} } };
}
