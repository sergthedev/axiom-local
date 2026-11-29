// Captures documentation screenshots, intro frames and a recording of the REAL interface running
// against the REAL Python service.
//
// What these are: Chrome (headless, 2x) driving the production interface served by the Vite dev
// server, whose development bridge starts the same Python service the desktop shell starts. Clicks
// are real input events (including "Run analysis"). Every number on screen is computed by the
// engine during this run. What these are NOT: screenshots of the Tauri window.
//
// Usage (from studio/):  npm run evidence            (all sets)
//                        node scripts/capture-evidence.mjs 1280x800   (one viewport only)
import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, readdirSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const here = path.dirname(fileURLToPath(import.meta.url));
const studio = path.resolve(here, "..");
const root = path.resolve(here, "..", "..", "docs", "evidence", "studio-001", "screenshots", "r1-after");
const chrome = process.env.AXIOM_CHROME ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const port = 1421;
const base = `http://127.0.0.1:${port}`;
const only = process.argv[2];

const dataDir = mkdtempSync(path.join(tmpdir(), "axiom-evidence-"));
const vite = spawn("npx", ["vite", "--port", String(port), "--strictPort", "--bypass-lock"], {
  cwd: studio,
  env: { ...process.env, AXIOM_STUDIO_DATA_DIR: dataDir },
  stdio: ["ignore", "pipe", "pipe"],
});
const started = Date.now();
for (;;) {
  try { if ((await fetch(base)).ok) break; } catch { /* not up yet */ }
  if (Date.now() - started > 40000) throw new Error("vite did not start");
  await new Promise((r) => setTimeout(r, 300));
}
const browser = await chromium.launch({ executablePath: chrome, headless: true });
const errors = [];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function newPage(width, height, extra = {}) {
  const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 2, colorScheme: "dark", locale: "en-US", ...extra });
  const page = await context.newPage();
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error" && !String(m.text()).includes("404")) errors.push(m.text()); });
  return { context, page };
}

/* ---------------------------------------------------------------- intro frames, video, logo */
async function introAndLogo() {
  const dir = path.join(root, "intro");
  mkdirSync(dir, { recursive: true });
  const { context, page } = await newPage(1280, 800);
  for (const t of [0, 400, 800, 1150, 1400, 1700, 1880]) {
    await page.goto(`${base}/?introAt=${t}`);
    await sleep(650);
    await page.screenshot({ path: path.join(dir, `intro-${String(t).padStart(4, "0")}ms.jpg`), type: "jpeg", quality: 86 });
    console.log("intro frame", t);
  }
  await context.close();

  // a real-time recording of one launch (WebM, 1280x800)
  const videoDir = mkdtempSync(path.join(tmpdir(), "axiom-video-"));
  const rec = await newPage(1280, 800, { recordVideo: { dir: videoDir, size: { width: 1280, height: 800 } }, deviceScaleFactor: 1 });
  await rec.page.goto(`${base}/`);
  await sleep(4200);
  await rec.context.close();
  const file = readdirSync(videoDir).find((f) => f.endsWith(".webm"));
  if (file) renameSync(path.join(videoDir, file), path.join(dir, "intro-launch-recording.webm"));
  rmSync(videoDir, { recursive: true, force: true });

  // logo: the locked geometry, full size, and flat variants at 16/24 px on dark and light
  const logoDir = path.join(root, "logo");
  mkdirSync(logoDir, { recursive: true });
  const brand = path.join(studio, "src", "brand");
  const svg = (name) => readFileSync(path.join(brand, name), "utf8");
  const sheet = await newPage(1200, 700);
  await sheet.page.setContent(`<body style="margin:0;background:#090b0e;display:grid;place-items:center;height:100vh;font-family:Inter,system-ui,sans-serif;color:#e4e8ee">
    <div style="display:flex;flex-direction:column;align-items:center;gap:56px">
      <div style="width:520px">${svg("axiom-mark-titanium.svg")}</div>
      <div style="font-weight:500;font-size:44px;letter-spacing:.42em;padding-left:.42em">AXIOM</div></div></body>`);
  await sheet.page.screenshot({ path: path.join(logoDir, "lockup-titanium-hires.jpg"), type: "jpeg", quality: 92 });
  const sizes = [16, 24, 32, 64];
  const row = (fillSvg, bg, fg) => `<div style="background:${bg};color:${fg};padding:24px 28px;display:flex;gap:28px;align-items:end">${sizes.map((s) => `<div style="width:${s}px">${fillSvg}</div>`).join("")}</div>`;
  await sheet.page.setContent(`<body style="margin:0;background:#808080;padding:40px;display:grid;gap:0;width:max-content">
    ${row(svg("axiom-mark-white.svg"), "#090b0e", "#fff")}${row(svg("axiom-mark-dark.svg"), "#f4f6f9", "#000")}${row(svg("axiom-mark-titanium.svg"), "#14171b", "#fff")}</body>`);
  await sheet.page.screenshot({ path: path.join(logoDir, "flat-and-titanium-16-24-32-64px.png"), type: "png" });
  await sheet.context.close();
}

/* ---------------------------------------------------------------- the working application */
async function walk(width, height, { full = true } = {}) {
  const out = path.join(root, `${width}x${height}`);
  mkdirSync(out, { recursive: true });
  const { context, page } = await newPage(width, height);
  const shot = async (name) => { await sleep(500); await page.screenshot({ path: path.join(out, `${name}.jpg`), type: "jpeg", quality: 84 }); console.log(`${width}x${height}`, name); };
  const click = (name, opts = {}) => page.getByRole("button", { name, ...opts }).first().click();
  const goto = async (screen) => { await page.getByRole("button", { name: screen }).first().click(); await sleep(250); };
  const runCurrent = async () => { await click("Review plan"); await page.getByText("Review before running").waitFor(); await click("Run analysis"); };

  await page.goto(`${base}/?nointro`);
  await page.getByText(/Backend: Ready/).first().waitFor({ timeout: 30000 });
  await shot("01-overview-empty");
  await click("Use the synthetic example");
  await page.locator(".sheet").waitFor();
  await shot("02-import-schema-review");
  await click("Confirm schema and load");
  await page.getByRole("button", { name: "Build an analysis" }).waitFor();
  await shot("03-dataset-explorer");
  await page.locator(".data-table th button").nth(3).click();
  await shot("03b-dataset-explorer-column-selected");

  await click("Build an analysis");
  await page.getByRole("radio", { name: /Relate/ }).click();
  await click("Review plan");
  await page.getByText("Review before running").waitFor();
  await shot("04-builder-guard-confirmation");
  await click("Run analysis");
  await page.getByText("Pearson r").first().waitFor();
  await page.locator("svg.chart circle").first().waitFor();
  await shot("05-result-relate");

  if (!full) {
    await goto("Dataset");
    await shot("06-dataset-narrow");
    await context.close();
    return;
  }
  await click("Create passport");
  await page.getByText("Fresh-process result equals the confirmed result").waitFor({ timeout: 30000 });
  await click("Replay in a fresh process");
  await page.getByText("Replay verdict").waitFor({ timeout: 30000 });
  await shot("06-passport-and-replay");

  await goto("Analysis");
  await page.getByRole("radio", { name: /Cluster/ }).click();
  await runCurrent();
  await page.getByText("Cluster means (original units)").waitFor();
  await page.locator("svg.chart circle").first().waitFor();
  await shot("07-result-cluster");

  await goto("Analysis");
  await page.getByRole("radio", { name: /Compare/ }).click();
  await runCurrent();
  await page.locator("svg.chart").first().waitFor();
  await shot("08-result-compare");

  await goto("Analysis");
  await page.getByRole("radio", { name: /Inspect/ }).click();
  await click("All columns");
  await runCurrent();
  await page.getByText("Display histogram").first().waitFor();
  await shot("09-result-inspect");

  await goto("Analysis");
  await page.getByRole("tab", { name: "AX-01" }).click();
  await shot("10-ax01-not-connected");
  await page.getByRole("tab", { name: "Inspector" }).click();

  await page.keyboard.press("Meta+k");
  await page.getByRole("dialog").waitFor();
  await shot("11-command-palette");
  await page.keyboard.press("Escape");

  // failure path: the person declares a column numeric that is not; the engine refuses
  const bad = path.join(dataDir, "malformed_example.csv");
  writeFileSync(bad, "region,income\nAlpha,1200\nBeta,n/a\nGamma,900\n");
  await page.evaluate((p) => window.__axiomDev.grantPath(p), bad);
  await page.locator(".sheet").waitFor();
  await page.getByRole("radiogroup", { name: /income: Type/ }).getByRole("radio", { name: "Numeric" }).click();
  await click("Confirm schema and load");
  await page.getByRole("alert").first().waitFor();
  await shot("12-error-malformed-beside-column");
  await click("Cancel");

  await goto("Settings");
  await shot("13-settings-dark");
  await page.getByRole("radio", { name: "Light" }).click();
  await sleep(400);
  await shot("14-settings-light");
  await goto("Overview");
  await shot("15-overview-light-with-recent");
  await page.getByRole("button", { name: "Settings" }).first().click();
  await page.getByRole("radio", { name: "Türkçe" }).click();
  await page.getByRole("radio", { name: "Koyu" }).click();
  await sleep(300);
  await goto("Genel Bakış");
  await shot("16-overview-turkish-dark");
  await page.getByRole("button", { name: "Ayarlar" }).first().click(); // restore English for the next set
  await page.getByRole("radio", { name: "English" }).click();
  await sleep(300);
  await context.close();
}

try {
  if (!only || only === "intro") await introAndLogo();
  if (!only || only === "1440x900") await walk(1440, 900);
  if (!only || only === "1280x800") await walk(1280, 800);
  if (!only || only === "1100x760") await walk(1100, 760, { full: false });
  if (!only || only === "900x700") await walk(900, 700, { full: false });
} finally {
  await browser.close();
  vite.kill("SIGTERM");
  rmSync(dataDir, { recursive: true, force: true });
}
if (errors.length) {
  console.log("page errors:", errors);
  process.exitCode = 1;
}
