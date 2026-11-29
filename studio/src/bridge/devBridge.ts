/**
 * Development bridge (vite dev only). Talks to the dev plugin in `dev/devBridgePlugin.ts`, which
 * starts the same Python service the desktop shell starts. It exists so the interface can be
 * iterated and tested against the real engine without a native build. It is never part of a
 * production build and is not the desktop application.
 */
import type { Bridge, Unsubscribe } from "./bridge";
import type { Granted, Reply, ShellStatus } from "./types";

type Pending = (reply: unknown) => void;

export function createDevBridge(): Bridge | null {
  const hot = import.meta.hot;
  if (!hot) return null;
  let seq = 0;
  const pending = new Map<number, Pending>();
  const statusListeners = new Set<(s: ShellStatus) => void>();
  const dropListeners = new Set<(d: { file_id?: string; name: string; rejected?: boolean }) => void>();
  hot.on("axiom:reply", (msg: { seq: number; value: unknown }) => {
    pending.get(msg.seq)?.(msg.value);
    pending.delete(msg.seq);
  });
  hot.on("axiom:status", (s: ShellStatus) => statusListeners.forEach((cb) => cb(s)));

  const request = <T,>(kind: string, payload: Record<string, unknown> = {}) =>
    new Promise<T>((resolve) => {
      const id = ++seq;
      pending.set(id, resolve as Pending);
      hot.send("axiom:request", { seq: id, kind, ...payload });
    });

  const grantPath = async (path: string): Promise<Granted | null> => {
    const g = await request<Granted | null>("grant", { path });
    if (g) dropListeners.forEach((cb) => cb({ file_id: g.file_id, name: g.name }));
    return g;
  };
  (window as unknown as { __axiomDev: unknown }).__axiomDev = { grantPath };

  const noop: Unsubscribe = () => undefined;
  return {
    kind: "dev",
    call: <T,>(op: string, params: Record<string, unknown> = {}, fileId?: string) =>
      request<Reply<T>>("call", { op, params, fileId: fileId ?? null }),
    pickCsv: async () => {
      const path = new URLSearchParams(window.location.search).get("csv");
      return path ? request<Granted | null>("grant", { path }) : request<Granted | null>("sample");
    },
    pickSave: (name) => request<Granted | null>("grant_save", { name }),
    pickPackFolder: async () => null, // the development bridge has no native dialog
    grantSample: () => request<Granted | null>("sample"),
    buildInfo: async () => null,
    status: () => request<ShellStatus>("status"),
    restart: () => request<ShellStatus>("restart"),
    onStatus: (cb) => {
      statusListeners.add(cb);
      return () => statusListeners.delete(cb);
    },
    onFileDropped: (cb) => {
      dropListeners.add(cb);
      return () => dropListeners.delete(cb);
    },
    onDrag: () => noop,
  };
}
