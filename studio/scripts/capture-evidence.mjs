// Captures documentation screenshots of the REAL interface running against the REAL Python service.
//
// What these are: Chrome (headless, 1440x900 at 2x) driving the production interface served by the
// Vite dev server, whose development bridge starts the same Python service the desktop shell
// starts. Clicks are real input events (including "Run analysis"). Every number on screen is
// computed by the engine during this run.
// What these are NOT: screenshots of the Tauri desktop window (see docs/studio/README.md).
//
// Usage (from studio/):  npm run evidence
import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const here = path.dirname(fileURLToPath(import.meta.url));
const out = path.resolve(here, "..", "..", "docs", "evidence", "studio-001", "screenshots", "browser-dev-bridge");
const chrome = process.env.AXIOM_CHROME ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const port = 1421;
const base = `http://127.0.0.1:${port}`;
mkdirSync(out, { recursive: true });

const dataDir = mkdtempSync(path.join(tmpdir(), "axiom-evidence-"));
const vite = spawn("npx", ["vite", "--port", String(port), "--strictPort", "--bypass-lock"], {
  cwd: path.resolve(here, ".."),
  env: { ...process.env, AXIOM_STUDIO_DATA_DIR: dataDir },
  stdio: ["ignore", "pipe", "pipe"],
});
const started = Date.now();
for (;;) {
  try {
    if ((await fetch(base)).ok) break;
  } catch { /* not up yet */ }
  if (Date.now() - started > 40000) throw new Error("vite did not start");
  await new Promise((r) => setTimeout(r, 300));
}

const browser = await chromium.launch({ executablePath: chrome, headless: true });
const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2, colorScheme: "dark", locale: "en-US" });
const page = await context.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });

const shot = async (name) => {
  await page.waitForTimeout(450);
  await page.screenshot({ path: path.join(out, `${name}.jpg`), type: "jpeg", quality: 82 });
  console.log("captured", name);
};
const click = (name, opts = {}) => page.getByRole("button", { name, ...opts }).first().click();
const ready = async () => { await page.getByText(/Engine: Ready/).first().waitFor({ timeout: 30000 }); };
const goto = async (screen) => { await page.getByRole("button", { name: screen, exact: false }).first().click(); await page.waitForTimeout(250); };

try {
  for (const t of [500, 1150, 1750]) {
    await page.goto(`${base}/?introAt=${t}`);
    await page.waitForTimeout(700);
    await shot(`01-intro-${String(t).padStart(4, "0")}ms`);
  }

  await page.goto(`${base}/?nointro`);
  await ready();
  await shot("02-overview-empty");

  await click("Open the synthetic example");
  await page.getByText("Review the schema").waitFor();
  await shot("03-schema-review");

  await click("Confirm schema and load");
  await page.getByRole("button", { name: "Build an analysis" }).waitFor();
  await shot("04-dataset-explorer");

  await click("Build an analysis");
  await page.getByRole("radio", { name: /Relate/ }).click();
  await click("Review plan");
  await page.getByText("Review before running").waitFor();
  await shot("05-guard-preview-relate");

  await click("Run analysis");
  await page.getByText("Pearson r").waitFor();
  await page.locator("svg.chart circle").first().waitFor();
  await shot("06-result-relate");

  await click("Create passport");
  await page.getByText("Fresh-process result equals the confirmed result").waitFor({ timeout: 30000 });
  await click("Replay in a fresh process");
  await page.getByText("Replay verdict").waitFor({ timeout: 30000 });
  await shot("07-passport-and-replay");

  await goto("Analysis");
  await page.getByRole("radio", { name: /Cluster/ }).click();
  await click("Review plan");
  await page.getByText("Review before running").waitFor();
  await click("Run analysis");
  await page.getByText("Cluster means (original units)").waitFor();
  await page.locator("svg.chart circle").first().waitFor();
  await shot("08-result-cluster");

  await goto("Analysis");
  await page.getByRole("radio", { name: /Compare/ }).click();
  await click("Review plan");
  await page.getByText("Review before running").waitFor();
  await click("Run analysis");
  await page.getByText("Limitations and cautions").waitFor();
  await shot("09-result-compare");

  await goto("Analysis");
  await page.getByRole("radio", { name: /Inspect/ }).click();
  await click("All columns");
  await click("Review plan");
  await page.getByText("Review before running").waitFor();
  await click("Run analysis");
  await page.getByText("Display histogram").first().waitFor();
  await shot("10-result-inspect");

  await goto("Analysis");
  await page.getByRole("tab", { name: /AX-01/ }).click();
  await shot("11-ax01-not-connected");
  await page.getByRole("tab", { name: /Inspector/ }).click();

  await page.keyboard.press("Meta+k");
  await page.getByRole("dialog").waitFor();
  await shot("12-command-palette");
  await page.keyboard.press("Escape");

  // Failure path: a column the person declares numeric that is not. The engine refuses, the
  // interface shows its structured error, and nothing is loaded.
  const bad = path.join(dataDir, "malformed_example.csv");
  writeFileSync(bad, "region,income\nAlpha,1200\nBeta,n/a\nGamma,900\n");
  await page.evaluate((p) => window.__axiomDev.grantPath(p), bad);
  await page.getByText("Review the schema").waitFor();
  await page.getByRole("radiogroup", { name: /income: Type/ }).getByRole("radio", { name: "Numeric" }).click();
  await click("Confirm schema and load");
  await page.getByRole("alert").first().waitFor();
  await shot("13-error-malformed-structured");
  await click("Cancel");

  await goto("Settings");
  await page.getByRole("radio", { name: "Türkçe" }).click();
  await page.getByRole("radio", { name: "Açık" }).click();
  await page.waitForTimeout(500);
  await shot("14-settings-turkish-light");
  await page.getByRole("radio", { name: "Koyu" }).click();
  await page.getByRole("radio", { name: "English" }).click();
  await page.waitForTimeout(300);

  await goto("Overview");
  await shot("15-overview-with-recent");
} finally {
  await browser.close();
  vite.kill("SIGTERM");
  rmSync(dataDir, { recursive: true, force: true });
}
if (errors.length) {
  console.log("page errors:", errors);
  process.exitCode = 1;
}
