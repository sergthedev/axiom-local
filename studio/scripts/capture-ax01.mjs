// Captures the AX-01 section of Settings in two real states of the real service (headless Chrome, dev bridge):
//   not installed (no pack) and installed-not-loaded (a pack folder given in AXIOM_AX01_PACK_DIR).
// It never clicks "Load AX-01": no model is loaded and no inference runs. Browser/fixture evidence only.
//
// Usage (from studio/):  AXIOM_AX01_PACK_DIR=<pack folder> node scripts/capture-ax01.mjs [outDir]
import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const here = path.dirname(fileURLToPath(import.meta.url));
const studio = path.resolve(here, "..");
const out = path.resolve(process.argv[2] ?? path.join(studio, "..", "docs", "evidence", "studio-002", "ax01-ui"));
const chrome = process.env.AXIOM_CHROME ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
mkdirSync(out, { recursive: true });

async function shoot(port, packDir, name) {
  const env = { ...process.env, AXIOM_STUDIO_DATA_DIR: mkdtempSync(path.join(tmpdir(), "axiom-ax01-ui-")) };
  delete env.AXIOM_AX01_PACK_DIR;
  if (packDir) env.AXIOM_AX01_PACK_DIR = packDir;
  const vite = spawn("npx", ["vite", "--port", String(port), "--strictPort", "--bypass-lock"], { cwd: studio, env, stdio: "ignore" });
  const base = `http://127.0.0.1:${port}`;
  const started = Date.now();
  for (;;) {
    try { if ((await fetch(base)).ok) break; } catch { /* starting */ }
    if (Date.now() - started > 40000) throw new Error("vite did not start");
    await new Promise((r) => setTimeout(r, 300));
  }
  const browser = await chromium.launch({ executablePath: chrome, headless: true });
  try {
    const page = await (await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2, colorScheme: "dark" })).newPage();
    await page.goto(`${base}/?nointro`);
    await page.getByRole("button", { name: /Settings/ }).first().click();
    await page.waitForTimeout(1200);
    const heading = page.getByRole("heading", { name: /AX-01/ }).first();
    await heading.scrollIntoViewIfNeeded();
    await page.evaluate(() => { const el = document.getElementById("main-scroll"); if (el) el.scrollTop = el.scrollHeight; });
    await page.waitForTimeout(300);
    await page.screenshot({ path: path.join(out, `${name}.png`) });
    console.log("captured", name);
  } finally {
    await browser.close();
    vite.kill("SIGTERM");
  }
}

await shoot(1423, null, "settings-ax01-not-installed");
if (process.env.AXIOM_AX01_PACK_DIR) await shoot(1424, process.env.AXIOM_AX01_PACK_DIR, "settings-ax01-installed-not-loaded");
