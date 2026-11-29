// Deterministic frame renderer for the approved intro reference (STUDIO-002 intro hotfix).
//
// Opens docs/studio/intro-reference.html (the owner-approved Obsidian V2 / Material Study 02 source, unchanged) in
// headless Chrome, pauses EVERY CSS animation of the page, and for each frame sets the animations' currentTime to
// i / fps seconds before taking a screenshot. Nothing is recorded in real time: a slow machine produces the same
// frames. The stage is laid out at 800 x 400 CSS pixels (the width at which the reference's own clamp() font sizes
// are exactly its design values: wordmark 32 px = 4cqw) and rendered with deviceScaleFactor = width / 800, so a
// 2880 x 1440 master is a true vector re-render, not an upscale.
//
//   node render_frames.mjs --out <frames dir> [--fps 60] [--seconds 3.4] [--width 2880] [--times 0,0.75,1.5]
//
// Only render-time page CSS is injected (neutralise the preview page's padding and the stage's rounded corners,
// hide the preview-only controls); no animation, colour, geometry or text of the reference is changed.
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { chromium } from "playwright-core";

const here = path.dirname(fileURLToPath(import.meta.url));
const args = Object.fromEntries(
  process.argv.slice(2).reduce((acc, a, i, all) => (a.startsWith("--") ? [...acc, [a.slice(2), all[i + 1]]] : acc), []),
);
const out = path.resolve(args.out ?? "frames");
const fps = Number(args.fps ?? 60);
const seconds = Number(args.seconds ?? 3.4);
const width = Number(args.width ?? 2880);
const times = args.times ? args.times.split(",").map(Number) : null;
const reference = path.resolve(here, "..", "..", "docs", "studio", "intro-reference.html");
const chrome = process.env.AXIOM_CHROME ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const STAGE_W = 800;
const STAGE_H = 400;
const height = Math.round(width / 2);
mkdirSync(out, { recursive: true });

const browser = await chromium.launch({
  executablePath: chrome,
  headless: true,
  args: ["--force-color-profile=srgb", "--hide-scrollbars", "--disable-lcd-text", "--font-render-hinting=none"],
});
const records = [];
try {
  const context = await browser.newContext({
    viewport: { width: STAGE_W, height: STAGE_H },
    deviceScaleFactor: width / STAGE_W,
    colorScheme: "dark",
    reducedMotion: "no-preference",
  });
  const page = await context.newPage();
  await page.goto(pathToFileURL(reference).href);
  await page.addStyleTag({
    content: `html,body{margin:0!important;padding:0!important;max-width:none!important;background:#000!important}
      #stage{width:${STAGE_W}px!important;height:${STAGE_H}px!important;border-radius:0!important;min-height:0!important}
      .controls{display:none!important}`,
  });
  await page.evaluate(() => document.fonts.ready);
  const count = await page.evaluate(() => {
    window.__anims = document.getAnimations();
    window.__anims.forEach((a) => a.pause());
    return window.__anims.length;
  });
  if (count !== 7) throw new Error(`expected the 7 animations of the reference, found ${count}`);
  const frameTimes = times ?? Array.from({ length: Math.round(seconds * fps) }, (_, i) => i / fps);
  for (let i = 0; i < frameTimes.length; i += 1) {
    const t = frameTimes[i];
    await page.evaluate((ms) => window.__anims.forEach((a) => { a.currentTime = ms; }), t * 1000);
    const name = times ? `t_${t.toFixed(3)}.png` : `frame_${String(i).padStart(5, "0")}.png`;
    const png = await page.screenshot({ type: "png", clip: { x: 0, y: 0, width: STAGE_W, height: STAGE_H } });
    writeFileSync(path.join(out, name), png);
    records.push({ name, t, sha256: createHash("sha256").update(png).digest("hex") });
    if (i % 30 === 0) console.log(`frame ${i + 1}/${frameTimes.length}`);
  }
  const manifest = {
    schema: "axiom.intro-frames/1",
    reference_sha256: createHash("sha256").update(readFileSync(reference)).digest("hex"),
    stage_css_px: [STAGE_W, STAGE_H],
    device_scale_factor: width / STAGE_W,
    size_px: [width, height],
    fps,
    frames: records.length,
    animations_seeked: count,
    chrome: browser.version(),
    note: "PNG bytes depend on the Chrome build; compare the reference hash and pixel statistics, not PNG hashes, across machines.",
    records,
  };
  writeFileSync(path.join(out, "manifest.json"), JSON.stringify(manifest, null, 1));
} finally {
  await browser.close();
}
