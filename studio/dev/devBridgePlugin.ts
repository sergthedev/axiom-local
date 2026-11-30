/**
 * Vite dev-server plugin: a development stand-in for the desktop shell (never used in a build).
 *
 * It starts the same private Python service (`python -I -m axiom_studio`) and forwards
 * allow-listed operations from the page over the dev server's existing HMR channel, which is bound
 * to the loopback interface. File grants work like the shell's: the page holds opaque ids; paths
 * are accepted only under the repository's examples folder or the system temporary folder.
 */
import { spawn, type ChildProcessWithoutNullStreams } from "node:child_process";
import { existsSync, realpathSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import type { Plugin } from "vite";
import { ALLOWED_OPS } from "../src/bridge/ops.ts";

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, "..", "..");

type Kind = "open" | "save";
interface Grant { path: string; kind: Kind }

export function devBridgePlugin(): Plugin {
  return {
    name: "axiom-dev-bridge",
    apply: "serve",
    configureServer(server) {
      let child: ChildProcessWithoutNullStreams | null = null;
      let buffer = "";
      let counter = 0;
      let state: "starting" | "running" | "exited" | "failed" = "starting";
      let restarts = 0;
      const messages: string[] = [];
      const waiting = new Map<string, (v: unknown) => void>();
      const grants = new Map<string, Grant>();
      const allowedRoots = [path.join(repo, "examples"), realpathSync(tmpdir())];

      const status = () => ({ state, detail: state, restarts, last_messages: messages.slice(-20) });
      const failAll = (code: string) => {
        for (const resolve of waiting.values())
          resolve({ v: 1, id: null, ok: false, error: { code, message: "the analysis engine stopped", type: "ShellError", details: {} } });
        waiting.clear();
      };
      const start = () => {
        const python = process.env.AXIOM_STUDIO_PYTHON ?? path.join(repo, ".venv", "bin", "python");
        if (!existsSync(python)) { state = "failed"; return; }
        const dataDir = process.env.AXIOM_STUDIO_DATA_DIR ?? path.join(repo, "studio", ".dev-data");
        child = spawn(python, ["-I", "-m", "axiom_studio"], {
          cwd: tmpdir(),
          env: {
            PATH: process.env.PATH ?? "",
            HOME: process.env.HOME ?? "",
            AXIOM_STUDIO_DATA_DIR: dataDir,
            // development only: point the service at a model pack folder (never loads anything by itself)
            ...(process.env.AXIOM_AX01_PACK_DIR ? { AXIOM_AX01_PACK_DIR: process.env.AXIOM_AX01_PACK_DIR } : {}),
          },
        });
        state = "running";
        child.stdout.on("data", (chunk: Buffer) => {
          buffer += chunk.toString("utf8");
          let nl: number;
          while ((nl = buffer.indexOf("\n")) >= 0) {
            const line = buffer.slice(0, nl);
            buffer = buffer.slice(nl + 1);
            try {
              const value = JSON.parse(line) as { id?: string };
              if (value.id && waiting.has(value.id)) { waiting.get(value.id)!(value); waiting.delete(value.id); }
            } catch { /* a non-JSON line is dropped in development */ }
          }
        });
        child.stderr.on("data", (c: Buffer) => { messages.push(...c.toString("utf8").split("\n").filter(Boolean)); });
        child.on("exit", () => { state = "exited"; failAll("service_exited"); server.ws.send("axiom:status", status()); });
      };
      start();
      server.httpServer?.on("close", () => child?.kill());

      const grantOk = (p: string, kind: Kind) => {
        const resolved = kind === "open" ? (existsSync(p) ? realpathSync(p) : "") : path.resolve(p);
        if (!resolved || !path.isAbsolute(resolved)) return null;
        if (!allowedRoots.some((root) => resolved === root || resolved.startsWith(root + path.sep))) return null;
        if (kind === "open" && !statSync(resolved).isFile()) return null;
        const id = `dev${++counter}x${Math.floor(Math.random() * 1e8).toString(16)}`;
        grants.set(id, { path: resolved, kind });
        return { file_id: id, name: path.basename(resolved) };
      };

      server.ws.on("axiom:request", (data: Record<string, unknown>, client) => {
        const reply = (value: unknown) => client.send("axiom:reply", { seq: data.seq, value });
        const kind = data.kind;
        if (kind === "status") return reply(status());
        if (kind === "restart") { child?.kill(); restarts += 1; setTimeout(() => { start(); reply(status()); }, 150); return; }
        if (kind === "sample") return reply(grantOk(path.join(repo, "examples", "synthetic_regions.csv"), "open"));
        if (kind === "grant") return reply(grantOk(String(data.path ?? ""), "open"));
        if (kind === "grant_save") return reply(grantOk(path.join(tmpdir(), String(data.name ?? "export.json").replace(/[^A-Za-z0-9._-]/g, "_")), "save"));
        if (kind !== "call") return reply(null);
        const op = String(data.op);
        const fail = (code: string, message: string) => reply({ v: 1, id: null, ok: false, error: { code, message, type: "ShellError", details: {} } });
        if (!(ALLOWED_OPS as readonly string[]).includes(op)) return fail("operation_not_allowed", "this operation is not available");
        const params = { ...((data.params as Record<string, unknown>) ?? {}) };
        if ("path" in params) return fail("invalid_params", "paths cannot be supplied by the interface");
        const wantsFile = op === "probe_csv" || op === "load_dataset" || op === "load_matching_dataset" ? "open" : op === "export_artifact" ? "save" : null;
        if (wantsFile) {
          const g = typeof data.fileId === "string" ? grants.get(data.fileId) : undefined;
          if (!g || g.kind !== wantsFile) return fail("unknown_file", "this file was not granted by the person");
          params.path = g.path;
        } else if (data.fileId) return fail("invalid_params", "this operation takes no file");
        if (!child || state !== "running") return fail("service_unavailable", "the analysis engine is not running");
        const id = `d${++counter}`;
        waiting.set(id, reply);
        child.stdin.write(JSON.stringify({ v: 1, id, op, params }) + "\n");
      });
    },
  };
}
