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
const out = path.resolve(process.argv[2] ?? path.join(studio, "..", "docs", "evidence", "studio-002", "intro-hotfix", "browser-frames"));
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
// Fixture/browser evidence of the REAL intro component playing the real MP4 (held with ?introAt=<ms> by seeking the
// video): the required instants at the default window size, and one instant at other window shapes to show the
// letterbox/pillarbox fit. Chrome decodes the video itself; this is not the native WKWebView window.
const TIMES = [0, 750, 1500, 1880, 2520, 3050, 3383];
const SHAPES = [[1360, 820, "default"], [900, 600, "minimum"], [1920, 800, "wide"], [1280, 1024, "tall"]];
try {
  for (const [w, h, name] of SHAPES) {
    const context = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 2, colorScheme: "dark" });
    const page = await context.newPage();
    for (const t of name === "default" ? TIMES : [3050]) {
      await page.goto(`${base}/?introAt=${t}`);
      await page.waitForFunction((ms) => { const v = document.querySelector("video"); return v && v.readyState >= 2 && Math.abs(v.currentTime - ms / 1000) < 0.05; }, t, { timeout: 15000 });
      await new Promise((r) => setTimeout(r, 400));
      await page.screenshot({ path: path.join(out, `intro-${name}-${String(t).padStart(4, "0")}ms.jpg`), type: "jpeg", quality: 90 });
      console.log("frame", name, t);
    }
    await context.close();
  }
} finally {
  await browser.close();
  vite.kill("SIGTERM");
}
