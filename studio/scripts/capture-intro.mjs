// Captures frames of the REAL intro component (held at chosen instants with ?introAt=) in headless Chrome.
// These are fixture/browser frames for visual review of the choreography, NOT the Tauri window and NOT
// a performance measurement (see scripts/measure-intro.py for the native measurement).
//
// Usage (from studio/):  node scripts/capture-intro.mjs [outDir]
import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const here = path.dirname(fileURLToPath(import.meta.url));
const studio = path.resolve(here, "..");
const out = path.resolve(process.argv[2] ?? path.join(studio, "..", "docs", "evidence", "studio-002", "intro-frames"));
const chrome = process.env.AXIOM_CHROME ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const port = 1422;
const base = `http://127.0.0.1:${port}`;
mkdirSync(out, { recursive: true });
const dataDir = mkdtempSync(path.join(tmpdir(), "axiom-intro-"));
const vite = spawn("npx", ["vite", "--port", String(port), "--strictPort", "--bypass-lock"], {
  cwd: studio,
  env: { ...process.env, AXIOM_STUDIO_DATA_DIR: dataDir },
  stdio: "ignore",
});
const started = Date.now();
for (;;) {
  try { if ((await fetch(base)).ok) break; } catch { /* not up yet */ }
  if (Date.now() - started > 40000) throw new Error("vite did not start");
  await new Promise((r) => setTimeout(r, 300));
}
const browser = await chromium.launch({ executablePath: chrome, headless: true });
try {
  const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2, colorScheme: "dark" });
  const page = await context.newPage();
  for (const t of [0, 250, 450, 650, 850, 1000, 1150, 1300, 1450, 1650]) {
    await page.goto(`${base}/?introAt=${t}`);
    await new Promise((r) => setTimeout(r, 700));
    await page.screenshot({ path: path.join(out, `intro-${String(t).padStart(4, "0")}ms.jpg`), type: "jpeg", quality: 88 });
    console.log("frame", t);
  }
} finally {
  await browser.close();
  vite.kill("SIGTERM");
}
