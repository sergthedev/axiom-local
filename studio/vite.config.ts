/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { devBridgePlugin } from "./dev/devBridgePlugin.ts";

// The development bridge plugin exists only for `vite dev` (serve). It never runs in a build.
export default defineConfig(({ command, mode }) => ({
  plugins: [react(), ...(command === "serve" && mode !== "test" ? [devBridgePlugin()] : [])],
  clearScreen: false,
  server: { port: 1420, strictPort: true, host: "127.0.0.1" },
  build: { target: "safari16", sourcemap: false, chunkSizeWarningLimit: 700 },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
}));
